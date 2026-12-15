# -*- coding: utf-8 -*-
## Optional bulk email through the Mailgun HTTP API (batch sending).
##
## Starting or closing an election emails every voter. Sent one by one over
## SMTP inside a single request, a few hundred messages easily outlast the web
## server's worker timeout: the request is killed and its database changes are
## rolled back, but the emails that already went out are not.
##
## If private/appconfig.ini has a [mailgun] section, these messages are handed
## to Mailgun instead, in one request per 1000 recipients. Without it, SMTP is
## used exactly as before.

import json
import logging

mailgun_logger = logging.getLogger('web2py.app.evote.mailgun')

MAILGUN_BATCH_SIZE = 1000  # Mailgun's maximum recipients per batch request


def _mailgun_conf(key):
    try:
        return (myconf.take('mailgun.' + key) or '').strip() or None
    except Exception:
        return None

MAILGUN_API_KEY = _mailgun_conf('api_key')
MAILGUN_DOMAIN = _mailgun_conf('domain')
MAILGUN_API_BASE = (_mailgun_conf('api_base') or
                    'https://api.mailgun.net/v3').rstrip('/')
USE_MAILGUN = bool(MAILGUN_API_KEY and MAILGUN_DOMAIN)


def mailgun_batch_send(sender, subject, bodies, timeout=60):
    """Send one personalised plain-text message to each recipient.

    bodies: dict {email: message text}
    Returns the list of addresses Mailgun did not accept.
    """
    if mail.settings.server == 'logging':
        # same behaviour as gluon.tools.Mail for local requests
        for to, body in bodies.items():
            mailgun_logger.warning('email not sent (logging mode)\nFrom: %s\n'
                                   'To: %s\nSubject: %s\n\n%s',
                                   sender, to, subject, body)
        return []
    import requests
    endpoint = '%s/%s/messages' % (MAILGUN_API_BASE, MAILGUN_DOMAIN)
    items = list(bodies.items())
    failures = []
    for start in range(0, len(items), MAILGUN_BATCH_SIZE):
        chunk = dict(items[start:start + MAILGUN_BATCH_SIZE])
        data = {
            'from': sender,
            'to': list(chunk),
            'subject': subject,
            'text': '%recipient.body%',
            'recipient-variables': json.dumps(
                dict((to, {'body': body}) for to, body in chunk.items())),
        }
        try:
            r = requests.post(endpoint, auth=('api', MAILGUN_API_KEY),
                              data=data, timeout=timeout)
            ok = r.status_code == requests.codes.ok
            if not ok:
                mailgun_logger.error('Mailgun HTTP %s: %s',
                                     r.status_code, r.text[:500])
        except requests.RequestException as e:
            ok = False
            mailgun_logger.error('Mailgun request failed: %s', e)
        if not ok:
            failures.extend(chunk)
    return failures
