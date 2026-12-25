"""M3: execute the actual SQL file and export its answers and queries."""
import re
import duckdb
import pandas as pd
from src.data_loader import ROOT, PROCESSED, REPORTS, load_data

def answer_questions(orders, ledger, assignments, audit):
    con = duckdb.connect()
    for name, df in [("orders",orders),("store_costs",ledger),
                     ("assignments",assignments),("audit",audit)]:
        con.register(name, df)
    content = (ROOT/"sql"/"business_questions.sql").read_text(encoding="utf-8")
    blocks = re.split(r"(?m)^-- Q(\d+) \| (.+)$", content)
    answers = []
    tables = {}
    for i in range(1,len(blocks),3):
        number, question, query = blocks[i:i+3]
        query = query.strip()
        result = con.execute(query).df()
        tables[int(number)] = result
        answers.append(dict(question_id=f"Q{number}",question=question,
                            answer=result.to_string(index=False),sql_query=query))
    con.close()
    assert len(answers)==12
    return pd.DataFrame(answers), tables

def main():
    data = load_data()
    orders = pd.read_parquet(PROCESSED/"orders_economics.parquet")
    ledger = pd.read_parquet(PROCESSED/"store_cost_allocations.parquet")
    audit = pd.read_csv(REPORTS/"data_quality"/"cleaning_audit.csv")
    table, results = answer_questions(orders, ledger, data["experiment_assignment"], audit)
    table.to_csv(REPORTS/"answer_table.csv", index=False, encoding="utf-8")
    for n, df in results.items():
        print(f"\nQ{n}\n{df.to_string(index=False)}")
    return table, results

if __name__=="__main__":
    main()
