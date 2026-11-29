# Data

Put the raw export in `data/raw/` (it is git-ignored because the dataset is confidential):

    data/raw/Mitigata_Founders_Office_Assignment_Dataset.xlsx

The workbook must contain the 24 tabs of the assignment extract. `src/mitigata/clean.py::REQUIRED_COLUMNS`
lists every tab and column the pipeline reads; the run stops with a clear message if any is missing, a tab is
empty, or a currency has no FX rate.

`data/clean/` is created by the run (cleaned tables + `dq_log.csv`) and is also git-ignored.
