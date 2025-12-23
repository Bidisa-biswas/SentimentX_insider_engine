# ...existing imports...
import logging
from requests.exceptions import RequestException

# ...existing load_dotenv() and BASE_URL...
finnhub_api_key = os.getenv("FINNHUB_API_KEY")
if not finnhub_api_key:
    raise EnvironmentError("Missing FINNHUB_API_KEY environment variable")

# ...existing raw_data_dir creation but with a file check...
raw_data_dir = Path("data/raw/insider_trading")
if raw_data_dir.exists() and not raw_data_dir.is_dir():
    raise RuntimeError(f"{raw_data_dir} exists and is not a directory")
raw_data_dir.mkdir(parents=True, exist_ok=True)
output_file = raw_data_dir / "insider_trading_data.jsonl"

# constants (can also be loaded from env with defaults)
DEFAULT_LOOKBACK_DAYS = int(os.getenv("DEFAULT_LOOKBACK_DAYS", "7"))
RATE_LIMIT_SLEEP = float(os.getenv("RATE_LIMIT_SLEEP", "1.2"))

logger = logging.getLogger(__name__)

def fetch_insider_trading_data(start_date, end_date):
    session = requests.Session()
    with open(output_file, "a") as f:
        for single_date in date_range(start_date, end_date):
            date_str = single_date.strftime("%Y-%m-%d")
            logger.info("Fetching data for %s", date_str)
            url = f"{BASE_URL}/stock/insider-transactions"
            params = {"token": finnhub_api_key, "from": date_str, "to": date_str}

            # Basic retry/backoff loop
            attempts = 0
            backoff = RATE_LIMIT_SLEEP
            max_attempts = 4
            while attempts < max_attempts:
                try:
                    resp = session.get(url, params=params, timeout=10)
                except RequestException as exc:
                    logger.warning("Request failed for %s: %s. Retrying...", date_str, exc)
                    time.sleep(backoff)
                    backoff = min(backoff * 2, 60)
                    attempts += 1
                    continue

                if resp.status_code == 200:
                    try:
                        data = resp.json()
                    except ValueError:
                        logger.error("Invalid JSON for %s", date_str)
                        break
                    # if endpoint returns a dict { "data": [...] } handle it:
                    if isinstance(data, dict) and "data" in data:
                        items = data["data"]
                    else:
                        items = data
                    for record in items:
                        record["fetched_at"] = datetime.utcnow().isoformat()
                        f.write(json.dumps(record) + "\n")
                    break  # success -> break retry loop
                elif resp.status_code == 429:
                    retry_after = resp.headers.get("Retry-After")
                    sleep_for = float(retry_after) if retry_after else backoff
                    logger.warning("Rate limited; sleeping %s seconds", sleep_for)
                    time.sleep(sleep_for)
                    backoff = min(backoff * 2, 60)
                    attempts += 1
                elif 500 <= resp.status_code < 600:
                    logger.warning("Server error %s for %s; retrying after %s s", resp.status_code, date_str, backoff)
                    time.sleep(backoff)
                    backoff = min(backoff * 2, 60)
                    attempts += 1
                else:
                    logger.error("Error fetching %s: %s %s", date_str, resp.status_code, resp.text[:200])
                    break
            # end retry loop
            time.sleep(RATE_LIMIT_SLEEP)
    session.close()

###try to understand this date generator function here
def date_range(start_date, end_date):
    for n in range(int((end_date - start_date).days) + 1):
        yield start_date + timedelta(n)



