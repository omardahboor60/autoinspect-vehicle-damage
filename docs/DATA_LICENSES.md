# Dataset licences

Facts below come from the dataset pages and from the README inside the download (23 December 2026).
Check the pages again before anything is published.

| | Car Parts | VehiDE |
|---|---|---|
| Used for | Stage 1, vehicle parts (21 classes) | Stage 2, damage (7 classes) |
| Publisher | Humans in the Loop | Huynh, Tran, Huynh, Hoang, Nguyen |
| Source | [Kaggle](https://www.kaggle.com/datasets/humansintheloop/car-parts-and-car-damages), [publisher page](https://humansintheloop.org/resources/datasets/car-parts-and-car-damages-dataset/) | [Kaggle](https://www.kaggle.com/datasets/hendrichscullen/vehide-dataset-automatic-vehicle-damage-detection) |
| Version | Kaggle version 2 | v2 (cleaned release) |
| Downloaded | 23 December 2026 | 23 December 2026 |
| Licence | CC0 1.0 (public domain) | CC BY-NC 4.0 for annotations and packaging; images only for non-commercial research and education |
| Citation | Not required; given as good practice | Required |
| Redistribution | Allowed | Raw images and annotations: **no** |
| SHA-256 of the zip | `B7454257AA2AA08A7EA42003F8C1F15DB70E5D77D63567A4373414AE8A998577` | `CC1C6E1E09C68D28835F5E555C6AE7EE2C9FE40C713EC70D2AB66EFAF8284472` |

## What this means for the project

- **Commercial use:** a model trained on VehiDE must not be used commercially without permission from
  the VehiDE authors. AutoInspect AI is an academic prototype.
- **Cloud training:** the VehiDE README allows training in secure cloud environments. Keep the
  prepared archive in a private folder or a private Kaggle dataset (no public link).
- **Personal data:** many VehiDE photos carry a caption with a staff name or email, a phone number
  or the number plate. The conversion script covers the caption area. Plates that are visible on the
  car itself are **not** covered, so example images need a manual check before they go into the
  thesis, slides or a public repository.
- **Git:** no dataset images or converted archives are committed.

## Citation for VehiDE

- N. T. Huynh, N. N. D. Tran, A. T. Huynh, V.-D. Hoang, H. D. Nguyen, "VehiDE Dataset: New dataset
  for Automatic vehicle damage detection in Car insurance", KSE 2023,
  doi:10.1109/KSE59128.2023.10299490.
- N. T. Huynh, D. Hoang, H. D. Nguyen, "Powering AI-driven car damage identification based on the
  VeHIDE dataset", Journal of Information and Telecommunication, 2024,
  doi:10.1080/24751839.2024.2367387.

## CarDD (not used)

CarDD needs a signed licence form and supervisor approval. It is not downloaded and not part of any
split.
