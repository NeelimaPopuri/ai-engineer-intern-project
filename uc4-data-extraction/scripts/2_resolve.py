"""STEPS 2-6 / WHAT: entity resolution at scale with Splink (DuckDB backend) + polars.
WHY: the same person appears many times with typos, nicknames and gaps; counting rows or names gives the wrong number of people.

  1. normalize   polars expressions (vectorized, runs on all cores)
  2. model       Splink learns how much each field agreeing/disagreeing is worth
                 (Fellegi-Sunter model: m = P(agree | same person), u = P(agree | different people))
  3. block       only compare records sharing SSN / emp ID / email / name / name+DOB / phone
  4. predict     match probability for every candidate pair
  5. cluster     connected components above a threshold -> persona IDs
  6. evaluate    TP / FP / FN / TN against the ground truth
"""
import json
import time

import polars as pl
import splink.comparison_library as cl
from splink import DuckDBAPI, Linker, SettingsCreator, block_on

from config import OUT, TRUTH

CLUSTER_AT = 0.95
NICK = {"mike": "michael", "bob": "robert", "bill": "william", "jim": "james", "liz": "elizabeth",
        "jen": "jennifer", "chris": "christopher", "dan": "daniel", "matt": "matthew", "joe": "joseph",
        "tom": "thomas", "kate": "katherine", "rick": "richard", "tony": "anthony"}


# ====================================================================== 1. NORMALIZE (polars)
def normalize(df):
    name = pl.col("full_name").str.to_lowercase().str.replace_all(r"[^a-z ]", "").str.strip_chars()
    digits = lambda c: pl.col(c).str.replace_all(r"\D", "")                           # noqa: E731
    return df.with_columns(
        unique_id=pl.col("record_ref"),
        first_name=name.str.split(" ").list.first().replace(NICK),
        last_name=name.str.split(" ").list.last(),
        ssn_n=pl.when(digits("ssn").str.len_chars() == 9).then(digits("ssn")),
        emp_n=pl.when(digits("employee_id").str.len_chars() > 0).then(pl.lit("E") + digits("employee_id")),
        dob_n=pl.coalesce(pl.col("dob").str.to_date("%Y-%m-%d", strict=False),
                          pl.col("dob").str.to_date("%m/%d/%Y", strict=False)).cast(pl.String),
        email_n=pl.col("email").str.to_lowercase(),
        phone_n=pl.when(digits("phone").str.len_chars() >= 10).then(digits("phone").str.slice(-10)),
    ).with_columns(  # empty strings -> NULL so Splink treats them as "unknown", not "different"
        [pl.when(pl.col(c) != "").then(pl.col(c)).alias(c) for c in ["first_name", "last_name"]]
    )


def main():
    t0 = time.time()
    raw = pl.read_parquet(OUT / "extracted.parquet")
    truth = pl.read_parquet(TRUTH / "ground_truth.parquet").select("record_ref", "person_id")
    df = normalize(raw).join(truth, on="record_ref", how="left")
    model_df = df.select("unique_id", "source", "first_name", "last_name", "ssn_n", "emp_n", "dob_n",
                         "email_n", "phone_n", "person_id").to_pandas()
    print(f"normalized {len(df):,} records in {time.time() - t0:.1f}s")

    # ================================================================== 2-3. MODEL + BLOCKING
    settings = SettingsCreator(
        link_type="dedupe_only",
        comparisons=[
            cl.NameComparison("first_name"),                      # exact / Jaro-Winkler 0.92 / 0.88 / 0.7
            cl.NameComparison("last_name"),
            cl.DamerauLevenshteinAtThresholds("ssn_n", [1]),      # exact / one typo (incl. swapped digits)
            cl.ExactMatch("emp_n"),
            cl.DateOfBirthComparison("dob_n", input_is_string=True),
            cl.EmailComparison("email_n"),
            cl.ExactMatch("phone_n"),
        ],
        blocking_rules_to_generate_predictions=[
            block_on("ssn_n"), block_on("emp_n"), block_on("email_n"),
            block_on("first_name", "last_name"), block_on("last_name", "dob_n"),
            block_on("first_name", "dob_n"), block_on("phone_n"),
        ],
        additional_columns_to_retain=["person_id", "source"],
        retain_intermediate_calculation_columns=True,
    )
    db = DuckDBAPI()
    linker = Linker(db.register(model_df, table_name="records"), settings, log_level=30)

    t = time.time()
    linker.training.estimate_probability_two_random_records_match(
        [block_on("ssn_n"), block_on("emp_n")], recall=0.85)
    linker.training.estimate_u_using_random_sampling(max_pairs=5e6, seed=1)
    linker.training.estimate_parameters_using_expectation_maximisation(block_on("emp_n"))
    linker.training.estimate_parameters_using_expectation_maximisation(block_on("dob_n"))
    print(f"trained in {time.time() - t:.1f}s")

    # ================================================================== 4-5. PREDICT + CLUSTER
    t = time.time()
    preds = linker.inference.predict(threshold_match_probability=0.01)
    clusters = linker.clustering.cluster_pairwise_predictions_at_threshold(preds, CLUSTER_AT)
    pairs = pl.from_pandas(preds.as_pandas_dataframe())
    cl_df = pl.from_pandas(clusters.as_pandas_dataframe())[["unique_id", "cluster_id", "person_id", "source"]]
    print(f"predicted {len(pairs):,} candidate pairs and clustered in {time.time() - t:.1f}s")

    # A cluster with no SSN, employee ID or email anywhere cannot be counted as a known person
    strong = df.select("unique_id", has_id=pl.any_horizontal(
        pl.col("ssn_n").is_not_null(), pl.col("emp_n").is_not_null(), pl.col("email_n").is_not_null()))
    cl_df = cl_df.join(strong, on="unique_id")
    cluster_ok = cl_df.group_by("cluster_id").agg(pl.col("has_id").any().alias("ok"))
    persona_count = cluster_ok.filter("ok").height
    unresolved = cl_df.join(cluster_ok.filter(~pl.col("ok")), on="cluster_id").height

    # ================================================================== 6. EVALUATE
    n = len(cl_df)
    c2 = lambda col: (pl.col(col) * (pl.col(col) - 1) // 2).sum()                     # noqa: E731
    pred_pairs = cl_df.group_by("cluster_id").len().select(c2("len")).item()
    true_pairs = cl_df.group_by("person_id").len().select(c2("len")).item()
    tp = cl_df.group_by("cluster_id", "person_id").len().select(c2("len")).item()
    fp, fn = pred_pairs - tp, true_pairs - tp
    tn = n * (n - 1) // 2 - tp - fp - fn
    precision, recall = tp / (tp + fp), tp / (tp + fn)
    f1 = 2 * precision * recall / (precision + recall)

    # ---- why did errors happen? classify wrongly merged / wrongly split pairs
    scored = pairs.filter(pl.col("match_probability") >= CLUSTER_AT)
    fp_pairs = scored.filter(pl.col("person_id_l") != pl.col("person_id_r"))
    fp_reasons = fp_pairs.select(
        same_name=((pl.col("first_name_l") == pl.col("first_name_r")) & (pl.col("last_name_l") == pl.col("last_name_r"))).sum(),
        same_ssn=(pl.col("ssn_n_l") == pl.col("ssn_n_r")).sum(),
        same_dob=(pl.col("dob_n_l") == pl.col("dob_n_r")).sum(),
        same_phone=(pl.col("phone_n_l") == pl.col("phone_n_r")).sum(),
    ).to_dicts()[0] if len(fp_pairs) else {}

    by_source = cl_df.group_by("source").agg(
        records=pl.len(),
        in_singleton_cluster=pl.col("cluster_id").is_in(
            cl_df.group_by("cluster_id").len().filter(pl.col("len") == 1)["cluster_id"].implode()).sum())

    # ---- threshold sweep: higher threshold = fewer wrong merges, more missed matches
    sweep = []
    for th in [0.5, 0.8, 0.9, 0.95, 0.99, 0.999]:
        cdf = pl.from_pandas(linker.clustering.cluster_pairwise_predictions_at_threshold(
            preds, th).as_pandas_dataframe())[["cluster_id", "person_id"]]
        pp = cdf.group_by("cluster_id").len().select(c2("len")).item()
        tp_ = cdf.group_by("cluster_id", "person_id").len().select(c2("len")).item()
        sweep.append(dict(threshold=th, personas=cdf["cluster_id"].n_unique(), TP=tp_, FP=pp - tp_,
                          FN=true_pairs - tp_, precision=round(tp_ / pp, 5), recall=round(tp_ / true_pairs, 5)))

    # ================================================================== GOLDEN RECORDS
    mode = lambda c: pl.col(c).drop_nulls().mode().first().alias(c)                   # noqa: E731
    personas = (df.join(cl_df.select("unique_id", "cluster_id"), on="unique_id")
                .group_by("cluster_id").agg(
                    mode("full_name"), mode("ssn_n"), mode("emp_n"), mode("dob_n"), mode("email_n"),
                    mode("phone_n"), mode("department"), mode("manager_name"), mode("supervisor_name"),
                    n_records=pl.len(), sources=pl.col("source").unique().sort().str.join("|"),
                    n_distinct_ssn=pl.col("ssn_n").drop_nulls().n_unique(),
                    record_refs=pl.col("unique_id").str.join("|"))
                .with_columns(conflict=pl.col("n_distinct_ssn") > 1)
                .sort("cluster_id"))
    personas.write_parquet(OUT / "personas.parquet")
    personas.head(2000).write_csv(OUT / "personas_sample_2000.csv")
    cl_df.write_parquet(OUT / "record_to_persona.parquet")

    # ================================================================== CHARTS + MODEL
    linker.visualisations.match_weights_chart().save(str(OUT / "match_weights_chart.html"))
    linker.visualisations.m_u_parameters_chart().save(str(OUT / "m_u_parameters_chart.html"))
    linker.misc.save_model_to_json(str(OUT / "splink_model.json"), overwrite=True)

    summary = dict(
        records=n, true_people=cl_df["person_id"].n_unique(), persona_count=persona_count,
        unresolved_records=unresolved, total_clusters=cl_df["cluster_id"].n_unique(),
        candidate_pairs_scored=len(pairs), all_possible_pairs=n * (n - 1) // 2,
        cluster_threshold=CLUSTER_AT,
        confusion_matrix=dict(TP=tp, FP=fp, FN=fn, TN=tn),
        precision=round(precision, 5), recall=round(recall, 5), f1=round(f1, 5),
        wrongly_merged_pairs_shared=fp_reasons,
        clusters_with_conflicting_ssn=personas.filter("conflict").height,
        singletons_by_source=by_source.sort("source").to_dicts(),
        threshold_sweep=sweep,
        runtime_seconds=round(time.time() - t0, 1),
    )
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
