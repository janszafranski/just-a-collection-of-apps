# just a... SOCIALscheduler

Plan, queue and send posts to social media from your own desktop. There's no account with us, no cloud and no subscription.

- **Calendar**: month and week views. Drag a post to another day or hour to reschedule it.
- **Queue**: weekly time slots (Tools ▸ Queue Time Slots). "Add to the queue" takes the next free slot.
- **Compose**: text, up to 4 pictures with alt text, and an optional different text per platform. A live character count is shown for every platform you've picked, plus a preview per platform.
- **Drafts**, **repeating posts** (daily, weekly or monthly, with an optional end date), and **History** with sent/failed, the link to the live post, the platform's own error message and **Retry** (which sends only to the accounts that missed it).
- **Time zone** is Europe/London by default (Tools ▸ Settings). A repeating post keeps its local time across the clock change.
- **Failures** raise a desktop notice and are counted in the window.
- **Best times**: it shows the hours your own posts have gone out at most. No analytics API is used.
- **Posting while the window is closed**: a systemd *user* timer runs `scheduler_core.py --run-due` once a minute. It needs no root and installs nothing outside your home directory. Turn it on or off with Tools ▸ Post While This Window Is Closed.

Logins are kept in your desktop keyring (libsecret, through `secret-tool`). They are never written to a file.

## Platforms

| Platform | Works with | What you need |
| --- | --- | --- |
| Mastodon | any server, OAuth in your browser | just your account |
| Bluesky | handle + **app password** | an app password from Bluesky ▸ Settings ▸ Privacy and security ▸ App passwords |
| Facebook Pages | Graph API | a free Meta developer app with `pages_manage_posts`; publishing needs Meta App Review |
| Instagram (business/creator) | Graph API, through the Facebook sign-in | as above, plus a public picture folder (Instagram only fetches pictures from a web address) |
| Threads | Threads API, text posts | a Meta developer app with the Threads API |
| LinkedIn | Posts API | a free LinkedIn developer app with "Share on LinkedIn" |
| Pinterest | API v5 pins | a free Pinterest developer app (trial access first) |
| X | API v2 | a developer app on a tier that can post. X charges for that tier, and this app pays for nothing. |

For the developer-app platforms, set the app's redirect address to `http://127.0.0.1:8765/callback`.

## From PAGEdesigner

In PAGEdesigner, **Publish ▸ Publish to Social Media…** renders your pages at each platform's size and either posts them straight away or sends them to the scheduler. **Publish ▸ Open Social Scheduler** opens this window. Both go through the command line:

    socialscheduler --accounts-json        # the accounts and platform limits, as JSON
    socialscheduler --submit job.json      # "when": "now" | "queue" | "draft" | ISO time
    socialscheduler --compose job.json     # open the window with the post ready to edit

## Install

    bash apps/socialscheduler/install.sh

Needs `pyside6` and `libsecret` (for `secret-tool`).

## Tests

    python3 apps/socialscheduler/test_scheduler.py

This runs against a local mock of the real Mastodon and Bluesky endpoints, so no real account is needed.
