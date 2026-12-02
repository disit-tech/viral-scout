# Meta ads: readiness gate (read BEFORE building any Meta campaign)

Source: Meta's own guide, https://www.facebook.com/business/m/conversion-campaign. Before relying on it, re-read the
page and the playbook it links ("Sales Objective Playbook", plus the help pages "About the conversions objective"
and "How to choose the right ad objective"). Meta changes them.

**If the guide says the account is not ready, it is not ready.** Don't launch, and don't switch the optimization
goal (landing page views, link clicks…) just to get around a readiness rule. Tell the owner what's missing and stop.

## The checklist (every item passes, or nothing launches)

| # | Check | How to verify |
|---|---|---|
| 1 | **Meta Pixel installed correctly** | Load the landing page in Playwright with a *normal desktop user agent*; there must be a request to `facebook.com/tr?...&ev=PageView` with the pixel id. Headless Chrome's default UA gets no hit, which is a false negative. Also Events Manager → pixel → Test events. |
| 2 | **Pixel events set up** for the action you want: the form submit fires `Lead` | Grep the site's tracking code (`fbq('track','Lead')` or its wrapper). |
| 3 | **At least 50 events a week** on the exact event the campaign optimizes for (Meta: "choose an event that has at least 50 pixel fires a week for your campaign to get optimal results") | `ads_get_dataset_stats` (meta-ads MCP) on the pixel, last 7 days, `event_name` = that event. Stats lag about an hour. |
| 4 | **Conversions API** sending server events (Meta recommends it for targeting, cost per action and measurement) | The site's CAPI token env var is set (e.g. `META_CAPI_TOKEN` in Vercel) and the site was redeployed after setting it. |
| 5 | **Budget can reach the 50/week.** Weekly budget ÷ target cost per result ≥ 50 | $4/day = $28/week; at $40 per lead that's under 1 lead a week, so it fails. |
| 6 | **Creative approved by the owner** | Show the image or mockup and get an explicit "yes" for that creative. Organic reels and studio films are not ad creatives. |

Check 3 is the one a new business fails. It's met with free traffic (organic posts, door hangers, Google
Business Profile, Google Ads once billing works), not by buying traffic on Meta.

## Meta screens and their quirks (learned 2026-12-01)

- **Meta's "Daily spending limit (set by Meta)"** in Billing hub is Meta's own ceiling, based on payment
  history. Nobody can edit it. The owner's hard stop is **Account spending limit** (Billing hub → Payment settings),
  a running total. No connector can set it; the owner does it by hand.
- **"Your ads were approved"** emails come after review even when the ads are paused. They say "scheduled or
  running" either way. Read `effective_status` and spend in the account before telling the owner anything.
- **Conversions API token**: Events Manager → pixel → Settings → Conversions API → "Set up manually" (a wizard)
  or "Generate access token". In the wizard: business category *Professional services* (home services). Pick
  only the events the site sends (e.g. Schedule = booked, Purchase = paid). Tick only the parameters the site
  sends (Event ID, Value + Currency on Purchase, External ID, fbc, fbp). Leave contact details unticked when the
  privacy page promises none go to Meta. The token is shown once. It belongs in the host's env vars, not in chat;
  if it got pasted in chat, have it regenerated later.
- The CAPI token can't read the pixel (`GET /<pixel>` returns "Missing Permission"); that's normal. It only posts events.
- **Lead ads (instant forms)** need the Page to accept https://www.facebook.com/legal/leadgen/tos (check
  `leadgen_tos_accepted` with `ads_get_ad_account_pages`). Lead ads still need the volume from check 3 for
  optimization.
- **Uploading a local image** to the ad account: `ads_create_upload_url` may say "being gradually rolled out".
  Workaround: post the image to the Page as an *unpublished* photo (Graph `POST /<page>/photos` with
  `published=false`), read its `images[0].source`, then `ads_creative_upload_media` with `upload_source=URL`.
- A **new Instagram account** doesn't belong in ads until it has been warmed up by hand. Without a linked IG
  account, restrict placements to Facebook.
- Draft mode: `ads_activate_entity` with `publish_as_active=true` makes it live at once. Pausing is a status-only
  `ads_update_entity` and takes effect immediately (`is_draft=false`).
