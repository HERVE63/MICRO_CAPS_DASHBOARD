import csv, sys, math, datetime
import yfinance as yf
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
IAN="INOD UPST SOPH CRNC 4432.T 3687.T 4259.T AL2SI.PA 488280.KQ SOUN BBAI RXRX SERV PDYN AI 0007C0.KQ BRN.AX REKR".split()
def collect(symbol):
    row=dict(symbol=symbol, source="Yahoo Finance", collected_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(), status="MISSING", bid="", ask="", spread_pct="", quote_time="", currency="", error="")
    try:
        q=yf.Ticker(symbol).get_info()
        b,a,p=(float(q.get(k) or 0) for k in ("bid","ask","regularMarketPrice"))
        row.update(bid=b,ask=a,quote_time=q.get("regularMarketTime",""),currency=q.get("currency",""))
        if not all(math.isfinite(x) and x>0 for x in (b,a,p)) or a<=b:
            row["error"]="invalid or missing bid/ask/last"
        elif abs((a+b)/2/p-1)>0.10:
            row["error"]="midpoint inconsistent with last price"
        else:
            row.update(spread_pct=200*(a-b)/(a+b),status="INDICATIVE_UNTIMED")
            # regularMarketTime is last trade time, not bid/ask time.
    except Exception as e:
        row["error"]=str(e)
    return row
def main():
    with open("DONNEES/TEST_MOTEUR_V3.csv",encoding="utf-8-sig") as f:
        symbols=sorted(set(IAN+ [r["Ticker_cotation"] for r in csv.DictReader(f)]))
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows=list(pool.map(collect,symbols))
    with open("spread_probe.csv","w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
    print(len(rows),Counter(r["status"] for r in rows))
    if not any(r["status"]=="INDICATIVE_UNTIMED" for r in rows): return 2
    return 0
if __name__=="__main__": sys.exit(main())
