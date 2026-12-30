# Dataset sources

50 resumes of 50 different fictional candidates, balanced over input type and layout. 35 have one page and 15 have two.

| | single-column | multi-column | designed | total |
|---|---|---|---|---|
| text PDF | 6 | 6 | 5 | 17 |
| scanned PDF | 6 | 5 | 6 | 17 |
| image (JPG/PNG) | 5 | 6 | 5 | 16 |

| Source | License | Version |
|---|---|---|
| [Reactive-Resume](https://github.com/AmruthPillai/Reactive-Resume/tree/d7c902319476e79859281678d5dfef2f4325ede7/apps/web/public/templates/pdf) sample PDFs | MIT, see `licenses/Reactive-Resume_MIT.txt` | commit `d7c902319476e79859281678d5dfef2f4325ede7` |
| [resume-parsing-vision](https://huggingface.co/datasets/sukhrobnurali/resume-parsing-vision) by sukhrobnurali, fully synthetic; companion model `sukhrobnurali/qwen3vl-resume-parser` | CC BY 4.0 | revision `3c254be39d45f69c6e20bfb325b4e6ccb3b5e393` |

Notes:
- Built by `scripts/build_dataset.py` from local copies of both sources in `data/external/` (not part of the submission).
- "own template" means the text PDF, print original or PNG was rendered by us from the source record's field values, so it differs from the source's page image.
- The 17 scanned PDFs were printed on paper and scanned with a phone app (CamScanner), which adds its logo to each page. Their print originals are in `to_print/SCAN/`.
- The image files are digital exports, not camera photos: the JPGs were rendered at 200 dpi, quality 90, from `to_print/CHUP_ANH/`. Results on images therefore do not show how the system handles real photos.
- Both sources ship ground truth. It is not included in this dataset.
- The Reactive-Resume samples contain portrait photos whose origin is not stated by the project.

| File | Candidate | Role | Input type | Layout | Pages | Source | Status |
|---|---|---|---|---|---|---|---|
| `resumes/text_pdf/single-column/resume_001.pdf` | Daniel Brooks | Senior Software Engineer | text PDF | single-column | 1 | Reactive-Resume `bronzor` | ready |
| `resumes/text_pdf/single-column/resume_002.pdf` | Noah Williams | Information Security Analyst | text PDF | single-column | 1 | Reactive-Resume `scizor` | ready |
| `resumes/text_pdf/single-column/resume_003.pdf` | LUCAS MARTINS | Senior Product Manager | text PDF | single-column | 1 | Reactive-Resume `persian` | ready |
| `resumes/text_pdf/single-column/resume_004.pdf` | Alex Robinson | People & Culture Partner | text PDF | single-column | 1 | Reactive-Resume `meowth` | ready |
| `resumes/text_pdf/single-column/resume_005.pdf` | Valdis Krastinsh | Developer | text PDF | single-column | 2 | resume-parsing-vision `r00002`, own template `plain` | ready |
| `resumes/text_pdf/single-column/resume_006.pdf` | Cormac Featherstone | DB Administrator | text PDF | single-column | 2 | resume-parsing-vision `r00004`, own template `plain` | ready |
| `resumes/text_pdf/multi-column/resume_007.pdf` | Maya Bennett | Senior Product Designer | text PDF | multi-column | 1 | Reactive-Resume `azurill` | ready |
| `resumes/text_pdf/multi-column/resume_008.pdf` | Oliver Chen | Customer Success Lead | text PDF | multi-column | 1 | Reactive-Resume `leafish` | ready |
| `resumes/text_pdf/multi-column/resume_009.pdf` | Marcus Wexley | Data Specialist | text PDF | multi-column | 2 | resume-parsing-vision `r00005`, own template `rail` | ready |
| `resumes/text_pdf/multi-column/resume_010.pdf` | Lennart Rauschert | Business Analyst | text PDF | multi-column | 2 | resume-parsing-vision `r00008`, own template `rail` | ready |
| `resumes/text_pdf/multi-column/resume_011.pdf` | Oswin Faircloth | Solution Architect | text PDF | multi-column | 2 | resume-parsing-vision `r00006`, own template `rail` | ready |
| `resumes/text_pdf/multi-column/resume_012.pdf` | Imogen Featherwick | Data Scientist | text PDF | multi-column | 2 | resume-parsing-vision `r00015`, own template `rail` | ready |
| `resumes/text_pdf/designed/resume_013.pdf` | Leila Morgan | Brand & Creative Strategist | text PDF | designed | 1 | Reactive-Resume `chikorita` | ready |
| `resumes/text_pdf/designed/resume_014.pdf` | Ethan Park | Financial Planning & Analysis Manager | text PDF | designed | 1 | Reactive-Resume `lapras` | ready |
| `resumes/text_pdf/designed/resume_015.pdf` | Isabella Rossi | Hospitality & Guest Experience Manager | text PDF | designed | 1 | Reactive-Resume `porygon` | ready |
| `resumes/text_pdf/designed/resume_016.pdf` | Thaddeus Calloway-Renn | Frontend Developer | text PDF | designed | 2 | resume-parsing-vision `r00014`, own template `banner` | ready |
| `resumes/text_pdf/designed/resume_017.pdf` | Desmond Fairweather | Mobile Developer(IOS/Android) | text PDF | designed | 2 | resume-parsing-vision `r00044`, own template `dark` | ready |
| `resumes/scanned_pdf/single-column/resume_018.pdf` | Charlotte Wilson | Clinical Research Coordinator | scanned PDF | single-column | 1 | Reactive-Resume `onyx` | ready |
| `resumes/scanned_pdf/single-column/resume_019.pdf` | Gabriel Santos | Mechanical Design Engineer | scanned PDF | single-column | 1 | Reactive-Resume `rhyhorn` | ready |
| `resumes/scanned_pdf/single-column/resume_020.pdf` | Olufemi Adeyemi | Data Analyst | scanned PDF | single-column | 1 | resume-parsing-vision `r00054` | ready |
| `resumes/scanned_pdf/single-column/resume_021.pdf` | Greta Vollmar | DevOps Engineer | scanned PDF | single-column | 1 | resume-parsing-vision `r00113` | ready |
| `resumes/scanned_pdf/single-column/resume_022.pdf` | Heloise Bramwell | Full Stack Developer | scanned PDF | single-column | 2 | resume-parsing-vision `r00060` | ready |
| `resumes/scanned_pdf/single-column/resume_023.pdf` | Visvaldis Ozolins | Machine Learning Engineer | scanned PDF | single-column | 2 | resume-parsing-vision `r00177` | ready |
| `resumes/scanned_pdf/multi-column/resume_024.pdf` | Jarrett Holloway | Backend Developer | scanned PDF | multi-column | 1 | resume-parsing-vision `r00385` | ready |
| `resumes/scanned_pdf/multi-column/resume_025.pdf` | Ieva Skuja | Data Analyst | scanned PDF | multi-column | 1 | resume-parsing-vision `r00127` | ready |
| `resumes/scanned_pdf/multi-column/resume_026.pdf` | Aldis Vanadzins | Security Specialist | scanned PDF | multi-column | 2 | resume-parsing-vision `r00067` | ready |
| `resumes/scanned_pdf/multi-column/resume_027.pdf` | Mathis Weghorst | Product Owner | scanned PDF | multi-column | 2 | resume-parsing-vision `r00106` | ready |
| `resumes/scanned_pdf/multi-column/resume_028.pdf` | Botir Yusupov | Cloud Engineer | scanned PDF | multi-column | 2 | resume-parsing-vision `r00165` | ready |
| `resumes/scanned_pdf/designed/resume_029.pdf` | Sofia Reyes | Growth Marketing Manager | scanned PDF | designed | 1 | Reactive-Resume `gengar` | ready |
| `resumes/scanned_pdf/designed/resume_030.pdf` | Amelia Hart | Environmental Project Manager | scanned PDF | designed | 1 | Reactive-Resume `glalie` | ready |
| `resumes/scanned_pdf/designed/resume_031.pdf` | Adrian Cole | Data Analytics Lead | scanned PDF | designed | 1 | Reactive-Resume `ditgar` | ready |
| `resumes/scanned_pdf/designed/resume_032.pdf` | Katrin Vohwinkel | Frontend Developer | scanned PDF | designed | 1 | resume-parsing-vision `r00045`, own template `banner` | ready |
| `resumes/scanned_pdf/designed/resume_033.pdf` | Anneli Vingrava | Data Scientist | scanned PDF | designed | 2 | resume-parsing-vision `r00026`, own template `banner` | ready |
| `resumes/scanned_pdf/designed/resume_034.pdf` | Tatiana Brennecke | Machine Learning Engineer | scanned PDF | designed | 2 | resume-parsing-vision `r00086`, own template `dark` | ready |
| `resumes/image/single-column/resume_035.png` | James Walker | S E N I O R C O N T E N T D E S I G N E R | image (PNG) | single-column | 1 | Reactive-Resume `smeargle` | ready |
| `resumes/image/single-column/resume_036.png` | Lyle Pemberton | Full Stack Developer | image (PNG) | single-column | 1 | resume-parsing-vision `r00163` | ready |
| `resumes/image/multi-column/resume_037.png` | Orson Vance | Developer | image (PNG) | multi-column | 1 | resume-parsing-vision `r00520` | ready |
| `resumes/image/multi-column/resume_038.png` | Bryce Ashford | Backend Developer | image (PNG) | multi-column | 1 | resume-parsing-vision `r00540` | ready |
| `resumes/image/designed/resume_039.png` | Nina Patel | Architect & Urban Designer | image (PNG) | designed | 1 | Reactive-Resume `ditto` | ready |
| `resumes/image/designed/resume_040.png` | Pierce Hollanby | Frontend Developer | image (PNG) | designed | 1 | resume-parsing-vision `r00046`, own template `dark` | ready |
| `resumes/image/single-column/resume_041.jpg` | Marcus Evans | Operations & Supply Chain Manager | image (JPG) | single-column | 1 | Reactive-Resume `kakuna` | ready |
| `resumes/image/single-column/resume_042.jpg` | Devin Castellanos | Cloud Engineer | image (JPG) | single-column | 1 | resume-parsing-vision `r00307` | ready |
| `resumes/image/single-column/resume_043.jpg` | Greer Castellano | DevOps Engineer | image (JPG) | single-column | 1 | resume-parsing-vision `r00503` | ready |
| `resumes/image/multi-column/resume_044.jpg` | Ineta Vanagleja | Data Analyst | image (JPG) | multi-column | 1 | resume-parsing-vision `r00146` | ready |
| `resumes/image/multi-column/resume_045.jpg` | Lorelei Hagedorn | Data Scientist | image (JPG) | multi-column | 1 | resume-parsing-vision `r00192` | ready |
| `resumes/image/multi-column/resume_046.jpg` | Phoebe Larchmont | Machine Learning Engineer | image (JPG) | multi-column | 1 | resume-parsing-vision `r00228` | ready |
| `resumes/image/multi-column/resume_047.jpg` | Konstantin Achterberg | Mobile Developer(IOS/Android) | image (JPG) | multi-column | 1 | resume-parsing-vision `r00039` | ready |
| `resumes/image/designed/resume_048.jpg` | Grace Okafor | Learning Experience Designer | image (JPG) | designed | 1 | Reactive-Resume `pikachu` | ready |
| `resumes/image/designed/resume_049.jpg` | Della Marchetti | Product Owner | image (JPG) | designed | 1 | resume-parsing-vision `r00073`, own template `banner` | ready |
| `resumes/image/designed/resume_050.jpg` | Zigmunds Berzkalns | Security Specialist | image (JPG) | designed | 1 | resume-parsing-vision `r00093`, own template `dark` | ready |
