"""The forms of a key for the tests, put together here: no file holds a whole one."""

import base64

_LETTERS = "Ab3dEf6hIj9lMn2pQr5tUv8xYz1BcD4fGh7jKl0nOp"  # 42, made up


def _of(length):
    return (_LETTERS * 3)[:length]


def _block(words):
    return "-" * 5 + "BEGIN " + words + "-" * 5


#: {kind: its forms}, the kinds as `keyscan` names them.
FORMS = {
    "a private key": [_block("PRIVATE" + " KEY"), _block("RSA PRIVATE" + " KEY"),
                      _block("PGP PRIVATE" + " KEY BLOCK"),
                      *(base64.b64encode((_block(kind + "PRIVATE" + " KEY") + "\n" + _of(64))
                                         .encode()).decode()
                        for kind in ("", "RSA ", "EC ", "OPENSSH ", "ENCRYPTED "))],
    "an AWS key": ["AK" + "IA" + _of(16).upper(), "AS" + "IA" + _of(16).upper(),
                   "AB" + "SK" + _of(90),
                   "bedrock" + "-api-key-" + _of(100)],
    "a GitHub token": [front + "_" + _of(36) for front in
                       ("gh" + "p", "gh" + "o", "gh" + "u", "gh" + "s", "gh" + "r")]
    + ["github" + "_pat_" + _of(60),
       # Since October 2026: the number of the app and a signed text in three parts.
       "gh" + "s_1234567_" + ".".join(["ey" + "J" + _of(30), "ey" + "J" + _of(50), _of(90)])],
    "an OpenAI or Anthropic key": [
        "sk" + "-" + _of(48), "sk" + "-proj-" + _of(48),
        "sk" + "-ant-api03-" + "-".join([_of(12)] * 4),
        "sk" + "-" + "abcdefgh" * 4],
    "a Slack token": ["xo" + "x" + kind + "-" + _of(24) for kind in "abcdeoprs"]
    + ["xa" + "pp-1-" + _of(11) + "-" + _of(24),
       "https://hooks.slack" + ".com/services/T0AB12CD3/B0EF45GH6/" + _of(24)],
    "a Google key": ["AI" + "za" + _of(35), "AI" + "za" + _of(34) + "-",
                     "GOC" + "SPX-" + _of(28), "ya" + "29." + _of(60),
                     "ya" + "29.c.c0" + _of(90), "A" + "Q.Ab8" + _of(47),
                     "1/" + "/0g" + _of(80)],
    "a Stripe key": ["sk" + "_org_live_" + _of(24), "sk" + "_live_" + _of(24), "rk" + "_live_" + _of(24),
                     "wh" + "sec_" + _of(32)],
    "an npm token": ["np" + "m_" + _of(36)],
}

#: Ordinary notes: a link, a branch, names of files and folders.
ORDINARY = [
    "https://news.example.org/sk-hynix-says-hbm-chips-almost-sold-out-for-2025",
    "the branch feat/sk-login-page-remembers-the-last-team",
    "see work/task-key-scan-proposal-for-the-next-week.md",
    "the disk-usage-report-of-the-old-computers and the risk-table-for-next-year",
    "the script ghs_backup and ghs_... are names, as in ghs_nightly.sh or ghs_old-files",
    "FAQ. AQ.this-is-an-ordinary-heading-of-a-page-without-an-end and AQ.2026-12-30",
    "docs/walkthroughs_for_new_customers_and_partners_2026.md, for the Team in Berlin",
    "the column highs_and_lows_per_region_for_the_last_twelve_months",
    "the page fluxapp-production-deployment-guide-2026 and xapp-production-deployment-guide",
    "https://hooks.slack.com/services/... is the address, see api.slack.com/messaging/webhooks",
    "set bedrock-api-key-for-the-new-team, as in bedrock-api-key-rotation-of-December.md",
    "the ratio 1//0 has no value, and http://example.org/1//0-to-10-in-thirty-days-or-less",
    "the video ya29.c.com and sk_org_live_ alone, with nothing behind it",
    "certificate-authority-data: " + base64.b64encode(
        (_block("CERTIFICATE") + "\n" + _of(90)).encode()).decode(),
    "key: " + base64.b64encode((_block("PUBLIC" + " KEY") + "\n").encode()).decode(),
    "a word like MAKIAVELLIAN and the disk-project-of-2026-for-the-old-Computers-in-ops",
    "public keys begin with ssh-ed25519, and a block with BEGIN PUBLIC KEY",
]
