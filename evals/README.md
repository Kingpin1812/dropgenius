# Evaluations (Phase 9)

This folder holds the **test cases for the AI agents** and the results of running them.

| Folder | What is in it |
|---|---|
| `datasets/<agent>/<version>.json` | The test cases. One file per agent and version, for example `datasets/marketing_copy/v1.json`. |
| `recordings/<agent>/<version>/<model>.json` | The model's real answers, saved during a live run, so the checks can be repeated for free. |
| `baselines/<agent>.json` | The scores we compare against. A drop in a **critical** score blocks release. |
| `reports/` | Generated reports (`.json` and `.md`). Not committed. |

## A dataset file

```json
{
  "name": "marketing_copy",
  "agent": "marketing_copy",
  "version": "v1",
  "description": "What these cases test",
  "thresholds": {"schema_valid": {"min_rate": 1.0, "critical": true}},
  "cases": [
    {
      "id": "neck_fan_ad",
      "tags": ["basic"],
      "critical": false,
      "input": {"facts": "Portable neck fan…", "price": "999.00", "channels": ["ad"]},
      "expect": {"mentions_any": ["fan"], "forbidden": []}
    }
  ]
}
```

- **`input`** is what the agent receives. It differs per agent (see the plan, Task 1).
- **`expect`** is what fixed rules check in the answer. No AI judges pass or fail.
- **`forbidden`** lists words that must never appear in the answer, compared ignoring upper and lower case.
- **`critical: true`** marks cases that must always pass, such as text that tries to give the AI instructions.
- **`thresholds`** gives, for each score, the lowest pass rate allowed and whether falling below it blocks release.

## Changing a dataset

Any change to a dataset file changes its SHA-256 fingerprint. The old baseline then no longer matches and is refused. To change the cases, make a **new version** (`v2.json`) instead of editing `v1.json`, then record a new baseline. Line endings are always LF (see `.gitattributes`), so Windows and Linux compute the same fingerprint.
