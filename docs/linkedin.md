# LinkedIn: posting and Page stats within the rules

How viral-scout uses LinkedIn's official APIs, what LinkedIn allows, and what it doesn't. Read this before changing anything that calls LinkedIn or before turning on LinkedIn auto-posting for a business. Breaking these rules gets the app's API access removed ("Failure to comply with the terms will result in loss of API access", [restricted uses](https://learn.microsoft.com/en-us/linkedin/marketing/restricted-use-cases)).

Checked against LinkedIn's pages on 2026-12-10. Sources are at the end.

## Two apps, two jobs

| App | Products | Posts as | Keys |
|---|---|---|---|
| Profile app | *Share on LinkedIn* + *Sign In with LinkedIn using OpenID Connect* | a person (`urn:li:person:…`) | `LINKEDIN_CLIENT_ID` / `LINKEDIN_CLIENT_SECRET` |
| Page app | *Community Management API* and **nothing else** | the company Page (`urn:li:organization:…`) | `LINKEDIN_PAGE_CLIENT_ID` / `LINKEDIN_PAGE_CLIENT_SECRET` |

- LinkedIn: "Only request Community Management API Development tier access with new developer applications that don't have access to other API products." Never add a second product to the Page app (check its Products tab). For ads, Lead Sync or anything else, make another app.
- Don't create extra apps for the same use: the API Terms (3.1) forbid getting around call limits by "creating multiple Applications for identical, or largely similar, usage". One Page app serves every business.
- The keys live in the shared `.env`; each business's tokens are in `data/publish/<business>/keys.env` (git-ignored). The app id and secret never go into a profile or a committed file.

## Access tiers

A newly approved app is on the **Development tier**.

| | Development (now) | Standard |
|---|---|---|
| Calls | **500 per app per 24 h**, **100 per member per 24 h** (reset at midnight UTC) | not published; "no restrictions" on features |
| BATCH_GET endpoints | **blocked** | allowed |
| Social-action webhooks | off | on |
| Time | build and test "within twelve (12) months" of approval | no limit |

- Over the limit: HTTP 429. Daily use per endpoint: developer portal → the app → **Analytics** tab (an endpoint shows up only after one call that UTC day). LinkedIn emails at 75% of the app's quota, 1-2 hours late.
- Keep LinkedIn calls few: a text post is 1 call, an image post 3, a video post 3 + one per upload part. Stats: one call per endpoint per day, not per post.
- Never loop or retry on 429. Stop and try the next day.
- What happens after 12 months on Development is not written down. Apply for Standard before then.

### Applying for Standard tier

Only when the integration is built and tested. LinkedIn asks for:

1. the Standard tier access form, listing **exactly** the use cases we run (Marketing Terms 2.1: the API may not be used "for any use case other than the one(s) you specify");
2. a **screen recording** that shows each listed use case;
3. test credentials for the app.

No review time is promised, and an app "might not be upgraded even if they meet these minimum requirements". LinkedIn is also rolling out a *Technical Sign Off* for Community Management partners (token heartbeat, expiry and refresh handling, data-storage compliance and more). That is for tools sold to many clients; a business posting to its own Page asks its LinkedIn contact whether it applies.

## Scopes

The Page sign-in (`publish <p> connect linkedin --org <id>`) asks for only what it uses:

| Scope | Allows | We use it for |
|---|---|---|
| `w_organization_social` | post, comment, react as the Page | posting |
| `rw_organization_admin` | Page management and **reporting data** (followers, page views, post stats); ADMINISTRATOR only | Page stats |

Not requested, and not to be added without a reason written here: `r_organization_social`, `r_organization_social_feed`, `w_organization_social_feed` (reading or writing comments and reactions), `r_organization_followers` (follower member data). Those bring member data, with the strictest rules below.

- Asking for a scope the app doesn't have fails the sign-in. Changing the scopes invalidates every earlier token, and the Page admin signs in again.
- `r_organization_admin` is an Advertising / Lead Sync scope, not a Community Management one. The Page app uses `rw_organization_admin`.

## Who signs in

- The person who signs in must be an **ADMINISTRATOR** of the Page (Page → Admin tools → Manage admins). Posting and every stats endpoint need it; a token from someone without a role only returns errors.
- Page roles can't be given through the API: the business adds the admin by hand.
- Check roles: `GET /rest/organizationAcls?q=roleAssignee` (the signed-in member's Pages) with `X-Restli-Protocol-Version: 2.0.0` and `LinkedIn-Version`.

## Tokens

- Access token: **60 days** (`expires_in` 5184000). LinkedIn issues no longer-lived tokens.
- Refresh token: only for apps LinkedIn has enabled it for. When present it lasts **one year from the first sign-in**, and refreshing doesn't extend it. `connect` stores it as `LINKEDIN_REFRESH_TOKEN` when it comes back; check the app's Auth tab or the [token inspector](https://www.linkedin.com/developers/tools/oauth/token-inspector).
- No refresh token: the admin signs in again before day 60. Autopost warns a week before (`connect.expiring`). API Terms 5.2: when a member's token expires, "you must obtain that Member's consent again", so never work around an expired token.
- Either token can be revoked by LinkedIn at any time. A 401 means: sign in again.

## Versions

- Every call to `https://api.linkedin.com/rest/` sends `LinkedIn-Version: YYYYMM`. Unversioned calls fail.
- Each monthly version is supported for at least a year, then returns an error. `linkedin.mjs` uses the version from two months back, so it never sends one about to be retired. Don't pin a version.
- 202601 is retired on 2027-01-15.

## Automated posting: the open question

- The API Terms (3.1, item 26) forbid using the APIs "to automate posting on the LinkedIn Services".
- The Marketing API Terms win over the API Terms where they conflict (1.3) and list Page management as a service. Creating Page posts is a core Community Management use case, and scheduling tools use this API to publish posts at a set time.
- LinkedIn's pages don't settle it, so the safe rule for viral-scout until LinkedIn Developer Support answers ([ask here](https://www.linkedin.com/help/linkedin/ask/dsapi)):
  - **post only what a person at the business has written or approved**, at a scheduled time. That is a scheduler. Machine-written posts with nobody approving them are what the rule is about;
  - low volume: at most one LinkedIn post a day per business (`publish.posts.every_days.linkedin` keeps it lower);
  - no automated comments, reactions, reshares, follows or messages, as the Page or as a person;
  - no duplicate texts across businesses or repeats of the same post.
- **By hand from the bot** (`publish.by_hand: [linkedin]`): nothing goes to LinkedIn through the API. When a film or post with a `## LinkedIn` section is due, autopost sends its video or photo and then the LinkedIn text alone to the business's Telegram bot, once; the owner copies it and posts it. Films with `ai: true` get "AI voice." added to that text, since a hand post has no AI label. This is the safe setting until LinkedIn answers.
- When the answer comes, write it here with the date.

## What we may store, and for how long

From [Data Storage Requirements](https://learn.microsoft.com/en-us/linkedin/marketing/data-storage-requirements). When two rules cover the same field, the shorter one wins.

| Data | Longest storage |
|---|---|
| Page stats: followers, page views, post statistics (aggregate, no members) | **1 year** |
| The Page's own posts and their activity | 6 months (the Page signed in to our app) |
| Organization profile (name, size, industry, description) | 8 weeks (signed-in Page) |
| Post / share / organization ids and URNs | no limit |
| The admin's own id and profile | no limit |
| Other members' profile data (a commenter's name, photo, headline) | cache 24 hours, never store |
| Members' posts, likes, comments | 48 hours |

So: performance reports keep LinkedIn numbers for at most a year; reports older than that drop the LinkedIn figures. `published.jsonl` keeps post ids (allowed). Never write commenters' or followers' names into the vault, a report or a database.

## Never

- Scraping, crawling or a browser login to get LinkedIn data outside the API (API Terms 3.1). The LinkedIn Ad Library in the ads scout goes through Apify like the other sources (`APIFY_LINKEDIN_ADS_ACTOR`); keep it to public ad-library data.
- Using member data (who reacted, commented or follows) for ads, sales, leads, CRM, audiences, recruiting or mass messages; exporting it; combining it with other data; showing it to anyone outside that Page's business.
- Combining LinkedIn content with other LinkedIn content (3.1), or showing Community Management data in a social feed (for example the Page's posts as a feed on the business website).
- Sharing a business's LinkedIn stats with anyone except that business. The stats are for reporting to the Page's own business (Marketing Terms 3.1(a)).
- Fake or headless accounts; implying LinkedIn endorses us or that we are a LinkedIn partner; using LinkedIn's logo or name outside the app without approval.
- Engagement bait or mass promotional posting.

## Deleting data

- A business stops using the Page app, or LinkedIn reports a breach: delete its stored LinkedIn data (API Terms 4.5); on a business's or LinkedIn's request, within **10 days** (Marketing Terms 4.2).
- A member asks to have their data deleted: delete it immediately (4.4).
- Delete: `data/publish/<business>/keys.env` LinkedIn lines, LinkedIn rows in its performance data and reports.
- A security incident with LinkedIn data or tokens: report it to LinkedIn **within 24 hours** (7.1(d)).

## Checklist for a new business Page

1. The business adds its posting person as **ADMINISTRATOR** of its LinkedIn Page.
2. That person runs `python -m viral_scout publish <p> connect linkedin --org <page id>` and accepts both scopes.
3. Text posts for LinkedIn get their own `## LinkedIn` section (B2B audience); no section, no LinkedIn post.
4. Keep the approval rule above: a person writes or approves every LinkedIn post.
5. Watch the app's Analytics tab the first week: well under 500 calls a day for all businesses together.

## Sources

- Tiers and scopes: https://learn.microsoft.com/en-us/linkedin/marketing/increasing-access
- Community Management overview and FAQ: https://learn.microsoft.com/en-us/linkedin/marketing/community-management/community-management-overview
- Quick start (Standard tier application): https://learn.microsoft.com/en-us/linkedin/marketing/quick-start
- Rate limits: https://learn.microsoft.com/en-us/linkedin/shared/api-guide/concepts/rate-limits
- Page roles: https://learn.microsoft.com/en-us/linkedin/marketing/community-management/organizations/organization-access-control-by-role
- Stats endpoints: share-statistics, follower-statistics, page-statistics under https://learn.microsoft.com/en-us/linkedin/marketing/community-management/organizations/
- Tokens: https://learn.microsoft.com/en-us/linkedin/shared/authentication/authorization-code-flow, https://learn.microsoft.com/en-us/linkedin/shared/authentication/programmatic-refresh-tokens
- Versions: https://learn.microsoft.com/en-us/linkedin/marketing/versioning
- Storage: https://learn.microsoft.com/en-us/linkedin/marketing/data-storage-requirements
- Restricted uses: https://learn.microsoft.com/en-us/linkedin/marketing/restricted-use-cases
- Integration requirements (Technical Sign Off): https://learn.microsoft.com/en-us/linkedin/marketing/community-management/integration-requirements-community-management
- API Terms of Use: https://www.linkedin.com/legal/l/api-terms-of-use
- Marketing API Terms: https://www.linkedin.com/legal/l/marketing-api-terms
