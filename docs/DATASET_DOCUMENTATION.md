# AgroCare Dataset Documentation

## Local layout

Dataset files are downloaded under the repository's ignored `datasets/` directory:

```text
datasets/
  plantvillage/
    raw/                 # Upstream repository, including raw/color/
    train/
    validation/
    test/
    split_manifest.json
  plantdoc/
    raw/                 # Upstream repository and original train/test folders
```

The download command checks for an existing checkout and does not download it a
second time:

```bat
.venv\Scripts\python.exe scripts\download_datasets.py --dataset plantvillage --dataset plantdoc
```

If GitHub's Git transport disconnects during the large PlantVillage transfer,
download the source archive directly into `datasets\plantvillage\` with
`curl.exe -L --continue-at - -o plantvillage-source.zip
https://codeload.github.com/spMohanty/PlantVillage-Dataset/zip/refs/heads/master`.
Extract it there and place the extracted repository contents in
`datasets\plantvillage\raw\`. Do the same for PlantDoc using
`https://codeload.github.com/pratikkayal/PlantDoc-Dataset/zip/refs/heads/master`.
On Windows, prefer the provided script for PlantDoc because one upstream
filename contains a character that Windows cannot store. Do not put the
archives or extracted data outside this project. If using the
PlantVillage Kaggle mirror instead, download it through the Kaggle CLI into
`datasets\plantvillage\raw\`:

```bat
python -m pip install kaggle
set KAGGLE_USERNAME=your_kaggle_username
set KAGGLE_KEY=your_kaggle_api_key
kaggle datasets download -d emmarex/plantdisease --unzip -p datasets\plantvillage\raw
```

Alternatively, configure `%USERPROFILE%\.kaggle\kaggle.json` using the
credentials downloaded from your Kaggle account. Keep credentials local and
never commit them. After extraction, point the preparation script at the
folder containing the class directories. The GitHub source layout's nested
`raw\color` directory is detected automatically.

## Sources and usage terms

| Dataset | Source and citation | Licence / caveats |
|---|---|---|
| PlantVillage | [Source repository](https://github.com/spMohanty/PlantVillage-Dataset); Mohanty, Hughes & Salathé (2016), [DOI 10.3389/fpls.2016.01419](https://doi.org/10.3389/fpls.2016.01419). The upstream README reports 54,306 images across 14 crop species and 26 diseases. | The GitHub repository has no licence file. The official Hugging Face dataset card reports CC-BY-SA-3.0. Confirm the applicable terms and attribution before redistribution. |
| PlantDoc | [Source repository](https://github.com/pratikkayal/PlantDoc-Dataset); Singh et al. (2020), [DOI 10.1145/3371158.3371196](https://doi.org/10.1145/3371158.3371196). Upstream reports 2,598 field images, 13 plant species and up to 17 disease classes. | The repository includes CC-BY-4.0, but its README cautions that images were scraped from the internet; confirm rights for each image before redistribution. |

These are source-repository counts, not a claim that the files in a local
download have been validated. Generated validation output records the
download's actual readable image and per-class counts.

## Validate and prepare PlantVillage

The color subset is used to avoid mixing alternate grayscale and segmented
versions of the same source images:

```bat
.venv\Scripts\python.exe scripts\validate_datasets.py datasets\plantvillage\raw\raw\color --output datasets\plantvillage\source-validation.json
.venv\Scripts\python.exe scripts\prepare_datasets.py
```

Preparation verifies that each image can be fully decoded, excludes unreadable
images, removes exact SHA-256 duplicates before splitting, and writes a
reproducible 70/15/15 train/validation/test split. When the source includes the
PlantVillage `leaf-map.json`, all images assigned to the same physical leaf
group stay in a single split; otherwise, filename-based groups are used and
must not be treated as verified plant-level independence. The manifest records
the grouping source, mapped/fallback group counts, class counts, excluded
files, duplicate counts, the seed and source paths. Preparation fails if any
exact image or leaf group crosses splits and refuses to overwrite an existing
split.

PlantDoc's upstream `train/` and `test/` layout remains under its `raw/`
directory and is not mixed into PlantVillage training or validation data.
PlantDoc is an independent field-image source for a future, separately
documented external validation. If Windows cannot represent an upstream
filename, the GitHub archive fallback replaces invalid characters and
deterministically renames overlong or case-colliding filenames while
preserving the surrounding class-folder structure.

The local PlantDoc archive was inspected after extraction: it contains 2,578
labeled images in 28 class folders (2,342 train and 236 test). All 2,578
labeled images decoded successfully. The repository also contains one
illustrative `PlantDoc_Examples.png` at its root; it is not part of a labeled
class and is excluded from those counts.

## Data limitations

PlantVillage images are mostly controlled-background leaf images; accuracy on
these images does not establish field performance. PlantDoc has fewer, more
varied images and may have label/rights limitations. Neither dataset alone
supports a claim of field diagnosis or reliable rejection of non-leaf images.
Always validate on separate, locally sourced field photographs before using
the system to guide crop-management decisions.
