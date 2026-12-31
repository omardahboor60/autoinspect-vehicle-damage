# Project audit

State on 23 December 2026 (checklist phase 01). The findings come from commands and tests that were
run, not from reading alone. Details of the contract, schema and storage are in `API_CONTRACTS.md`,
`DATABASE_DESIGN.md` and `SYSTEM_ARCHITECTURE.md` and are not repeated here.

## Structure

| Folder | Content |
|---|---|
| `backend/app/api` | Routes under `/api/v1` |
| `backend/app/services` | Rules for accounts, inspections, photos, analysis, model registry, reports |
| `backend/app/pipeline` | Models, masks, damage-to-part matching, severity (worker only) |
| `backend/app/models`, `migrations` | 14 tables, one migration |
| `backend/app/storage` | Private photo files |
| `frontend/src/app`, `features`, `components`, `lib` | Pages, functions per topic, shared parts, API client |
| `ml/scripts`, `configs`, `reports` | Dataset audit, split and conversion, training |

## Checks

| Check | Result |
|---|---|
| `ruff`, `ruff format`, `mypy` (strict) | No findings |
| `tsc`, `eslint`, `prettier` | No findings |
| Tests | See `TEST_RESULTS.md` |
| `npm audit` (packages of the running site) | 0 known problems |
| `pip-audit` (backend environment) | 1 known problem, see A-10 |
| Paths used by the frontend | All exist in the backend |
| Private endpoints without sign-in | All answer `401` (tested from the generated API list) |

## Pages

| Page | State |
|---|---|
| `/`, `/research` | Work; text only |
| `/login`, `/register`, `/settings` | Work |
| `/dashboard` | Works; real counts and live backend state |
| `/inspections`, `/inspections/new` | Work; search, filter, upload with progress, repeatable saving |
| `/inspections/[id]` | Works; shows stored results when an analysis exists |
| `/inspections/[id]/report` | Works; creates reports and downloads the PDF |

Loading, empty and error states exist on the pages that read data. `frontend/e2e/pages.spec.ts` opens
every page at 360, 768 and 1366 px and checks accessibility.

## States of an inspection and an analysis

```
Inspection:  draft <-> ready                    (chosen by the user)
Analysis:    queued -> processing -> completed
                 ^          |------> partially_completed   (some photos failed)
                 |          |------> failed
                 +----------+   the worker stopped answering: repeated, three attempts in total
```

## Issues

| No. | Level | Issue | Effect | State |
|---|---|---|---|---|
| A-01 | Critical | No trained models | No damage results, so no accuracy numbers | Partly solved on 25 December 2026: the first models are trained and registered on the development computer; no test results yet |
| A-02 | High | Pillow 12.3.0 had 43 known security problems; the site opens uploaded photos with it | A prepared photo could attack the server | Fixed: Pillow 13 |
| A-03 | High | No price data | Cost stays unavailable | Open: needs quotations (phase 10) |
| A-04 | High | No severity cases rated by people | No Minor, Moderate or Severe category | Partly closed: three people without repair experience rated 60 cases, no usable limits; a rule by damage type is active and approved by the supervisor. Large damages still need an expert (phase 09) |
| A-05 | Medium | The status page failed as soon as a model was active | Dashboard error after training | Fixed in phase 11, with a test |
| A-06 | Medium | The evaluation script reports precision, recall, F1 and mAP, but not mask IoU, which the research names | One promised metric is missing | Fixed: IoU per class and on average, with tests |
| A-07 | Medium | The matching limits are not chosen | Damage is shown without a part | Done: 0.50 and 0.05, see `MODEL_TRAINING.md`; the part name can still be wrong |
| A-08 | Low | The site said "sign-in not available yet" to signed-in users and described finished steps as missing | Confusing | Fixed: notices follow the live state |
| A-09 | Low | Three pages were wider than a phone screen | Sideways scrolling | Fixed, with a test |
| A-10 | Low | CVE-2026-137940 in Pillow 13 has no fixed version | None now: it needs `ImageMath`, which this project does not use | Watch for an update |
| A-11 | Low | The generated API page does not mark which endpoints need sign-in | Documentation only; access is enforced | Fixed |
| A-12 | Low | Backend packages have version ranges but no lock file | A later installation can get other versions | Fixed: `backend/requirements.lock` |
| A-13 | Low | Sign-in limits are kept in memory | They restart with the server and do not work across several servers | Accepted for one server |
| A-14 | Medium | The test photos were measured at a threshold chosen on the same photos | The test result would look better than it is | Fixed: the threshold from the validation photos is used |
| A-15 | Low | The access log of the server contained the search text of users | Private text in a log | Fixed: own log line without it |
| A-16 | Low | Three places were unclear for screen readers | Harder to use | Fixed, with an automatic check |
| A-17 | Low | Expired sign-in entries are not removed | The browser name stays until the account is deleted | Open |
| A-18 | High | Saving failed with "database is locked" when the worker wrote at the same moment | Registration and other saving could fail at random while the worker runs | Fixed: requests that change data reserve the write lock first and wait, with a test |
| A-19 | Medium | The log of a failed database statement contained the email address and the password hash | Private data in a log | Fixed: values are hidden, with a test |

No unused npm package was found. Error answers contain a code and a short message; stack traces go only
to the server log.
