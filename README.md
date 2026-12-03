# OLED monitor deal finder

Checks deal sites and marketplaces every 5 minutes (GitHub Actions) for OLED gaming monitors that match
my criteria, and sends a phone notification through [ntfy](https://ntfy.sh) when one is under my price limit.

**Criteria** (edit in [config.yaml](config.yaml) and [models.yaml](models.yaml)):
- 27" or 32", 1440p or 4K, no ultrawide, ≥ 240 Hz, OLED (QD-OLED or WOLED)
- approved brands only (LG, Samsung, ASUS, MSI, Dell/Alienware, Gigabyte, AOC, Philips, Acer, BenQ, HP, Corsair, Sony, Lenovo)
- input that handles 4K ≥ 144 Hz (HDMI 2.1 / DP 1.4 DSC / DP 2.1); VESA mountable (adapter OK)
- all-in price limits (item + shipping + import VAT/fees, in GBP):

  | | New / open box | Used / refurbished |
  |---|---|---|
  | 32" | £400 | £300 |
  | 27" | £250 | £200 |

- listings mentioning burn-in, cracks, faults, dead pixels, "spares/repairs" etc. are dropped
  ("no burn-in" and "burn-in warranty" are fine)
- collection-only listings must be in London and within ~1.2 km of a Tube station

**Sources**: eBay UK/DE/US + eBay London collection (needs free API keys), HotUKDeals, MyDealz (DE),
Dealabs (FR), Slickdeals (US), Gumtree London.

## Setup

1. **Phone alerts (ntfy, no account):** install the ntfy app (iOS/Android), tap **+**, and subscribe to a
   long random topic name, e.g. `oled-deals-7f3k9q2x`. Anyone who knows the name can read it, so keep it random.
2. **Repo secret:** GitHub → Settings → Secrets and variables → Actions → New repository secret
   `NTFY_TOPIC` = that topic name.
3. **Test:** Actions → *OLED deal finder* → Run workflow → mode `test-notify`. A test notification should arrive.
4. **eBay (optional, recommended — it's the main source of used deals):**
   - sign up at <https://developer.ebay.com> (free), then *Application Keysets* → create a **Production** keyset
     (it may ask you to set up or opt out of "marketplace account deletion" notifications — opting out is fine
     for an app that only searches).
   - add secrets `EBAY_CLIENT_ID` (App ID) and `EBAY_CLIENT_SECRET` (Cert ID).

The schedule then runs on its own. `state/seen.json` records what has been sent so you aren't alerted twice
(you are alerted again if the price drops ≥ 5%); it's only committed when something new was sent.

## Running locally

```powershell
python -m venv .venv; .venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m finder --dry-run -v     # print matches/alerts, send nothing
.venv\Scripts\python -m pytest -q
```

### Gumtree from your own PC

Gumtree has bot protection that tends to block GitHub's servers. If the Actions log keeps showing
`Gumtree ... no result tiles found`, set `gumtree: enabled: false` in config.yaml and run it from your PC every
30 minutes with Task Scheduler instead (only while the PC is on):

```powershell
$env:NTFY_TOPIC = "your-topic"   # or set it as a user environment variable
.venv\Scripts\python -m finder --only gumtree --state-dir state-local
```

## Adding models

New monitors come out all the time. Unknown models are still alerted if the title states brand, OLED, size,
resolution and refresh rate (marked "model not in the known list"). To add one properly, add a line to
[models.yaml](models.yaml).

## Notes on GitHub Actions

Public repo: unlimited free minutes. Cron runs every 5 minutes at best and is often delayed. GitHub disables
schedules after 60 days without commits; the workflow commits a heartbeat file monthly to prevent that.
