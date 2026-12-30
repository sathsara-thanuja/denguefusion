# %%
import pandas as pd
reports = pd.read_csv("data/dummy/reports.csv", encoding="utf-8-sig")
pairs = pd.read_csv("data/dummy/pairs_to_label.csv", encoding="utf-8-sig")
key = pd.read_csv("data/dummy/answer_key.csv", encoding="utf-8-sig")
print(reports.shape, pairs.shape, key.shape)
print(pairs[["description_a", "description_b", "distance_m", "days_apart"]].head())
print(key["true_label"].value_counts())