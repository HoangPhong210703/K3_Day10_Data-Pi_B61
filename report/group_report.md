# GROUP REPORT — DAY 10: DATA PIPELINE & DATA OBSERVABILITY

> Báo cáo được tổng hợp từ code, artifact trong `data/`, hướng dẫn tại `report/README.md` và luồng 5 vai trò trong `report/individual_report.md`. Thông tin thành viên đã được dùng để tạo năm báo cáo cá nhân theo MSSV.

## 1. Thông tin bài nộp

| Thông tin | Nội dung |
| --- | --- |
| Khóa/Lớp | K3 |
| Tên nhóm | `K3_Day10_Data-Pi_B61` |
| Repository | `K3_Day10_Data-Pi_B61` — `https://github.com/HoangPhong210703/K3_Day10_Data-Pi_B61` |
| Ngày hoàn thành báo cáo | 2026-08-06 |

### Thành viên và phân công

| STT | Họ và tên | MSSV | Vai trò chính | Module/deliverable sở hữu |
| --: | --- | --- | --- | --- |
| 1 | `Hoàng Nguyễn Phong` | `2A202601077` | Pipeline integrator | `src/core/`, `src/pipelines/`, entrypoints; orchestration và evidence |
| 2 | `Nguyễn Văn Đạt` | `2A202601969` | Ingestion owner | `src/ingestion/crossref.py`, raw snapshot và lineage |
| 3 | `Trần Nguyễn Thế Nhật` | `2A202601155` | Cleaning & corruption owner | `cleaning.py`, `corruption.py`, clean/corrupted/repaired data |
| 4 | `Nguyễn Trọng Toàn` | `2A202601493` | RAG & agent owner | `src/retrieval/`, Gemini embeddings, Chroma, search/lookup/agent |
| 5 | `Nguyễn Đình Phúc` | `2A202601835` | Evaluation & observability owner | `src/evaluation/`, `src/observability/`, metrics, quality/freshness và reports |

## 2. Tóm tắt kết quả

Nhóm đã hoàn thành luồng Crossref → raw snapshot → cleaning → Gemini embedding/Chroma → evaluation baseline → quality/freshness → corruption có kiểm soát → re-index/re-evaluate → repair từ raw → comparison report. Pipeline xử lý 24 Crossref records và tạo test set cố định gồm 24 câu hỏi. Baseline đạt `retrieval_hit_rate=1.0`, `mean_token_f1=1.0`, quality/freshness đều `PASS`. Corruption làm dataset còn 23 rows, tạo 2 duplicate IDs, 4 short/blank summaries và 3 stale rows; retrieval hit giảm còn `0.5`, token F1 còn `0.4364`, quality/freshness chuyển thành `FAIL`. Ba latest records bị xóa gây 9 misses trực tiếp; một record vừa blank summary vừa truncate title gây thêm 3 misses. Repair không sửa tay corrupted data mà reload cùng raw snapshot, clean và build index lại; dataset trở về 24 rows, các lỗi quality về 0 và retrieval/token F1 phục hồi về `1.0`.

Hai giới hạn quan trọng còn lại là phương pháp judge không đồng nhất—baseline dùng fallback heuristic cho 24/24 verdict, còn corrupted/repaired không ghi nhận fallback—và ba embedding manifests chứa đường dẫn tuyệt đối từ các workspace khác. Vì vậy nhóm dùng retrieval, token F1 và observability làm bằng chứng chính; cần chạy lại trong repository hiện tại với cùng judge mode và đường dẫn portable trước khi xác nhận bản release cuối.

## 3. Kiến trúc và luồng dữ liệu

### Luồng end-to-end

```text
Crossref REST API
    -> data/raw/crossref_response.json + crossref_records.json
    -> normalize/filter/deduplicate + clean schema
    -> data/clean/papers_clean.{csv,json}
    -> Gemini embeddings + Chroma collection papers-baseline
    -> 24-question fixed evaluation set
    -> baseline answers/metrics + quality/freshness + phase1 report
    -> deterministic corruption (seed 42) + corruption log
    -> papers-corrupted + answers/metrics + quality/freshness
    -> reload the same raw snapshot + clean/build again
    -> papers-repaired + answers/metrics + quality/freshness
    -> data/reports/corruption_report.md
```

### Trách nhiệm của từng khối

| Khối | Input | Xử lý chính | Output/artifact | Owner |
| --- | --- | --- | --- | --- |
| Ingestion | Crossref query/filter | Request timeout, retry/backoff, parse JATS/date/authors/URLs | `data/raw/crossref_response.json`, `crossref_records.json` | Thành viên 2 |
| Cleaning | 24 `PaperRecord` | Normalize, validate, deduplicate DOI, derive fields | `data/clean/papers_clean.csv`, `.json` | Thành viên 3 |
| Embedding/index | Clean dataframe, `text_for_embedding` | Gemini embeddings, persist Chroma, map metadata | `data/embeddings/*.json`, `data/chroma/` | Thành viên 4 |
| Evaluation | Fixed test set + corresponding index | Retrieval, extract answer, token F1, judge verdict | `data/eval/test_set.json`, `data/results/*answers.json`, `*metrics.json` | Thành viên 5 |
| Observability | Dataframe + settings | Row/ID/title/summary/freshness checks và reports | `data/quality/*.json`, `data/reports/*.md` | Thành viên 5 |
| Corruption/repair | Baseline clean + raw snapshot | Six deterministic corruptions; repair by re-cleaning raw | Corrupted/repaired clean data, log | Thành viên 3 |
| Orchestration | Settings và module contracts | Enforce baseline before corruption; run stages in order | Phase 1 và comparison artifacts | Thành viên 1 |

## 4. Cách tái hiện kết quả

### Cấu hình không chứa secret

| Biến/cấu hình | Giá trị sử dụng/được code cấu hình |
| --- | --- |
| `LLM_PROVIDER` | Mặc định `gemini`; provider runtime không được ghi trong artifact |
| `LLM_MODEL` | Mặc định `gemini-2.5-flash`; model runtime không được ghi trong artifact |
| Embedding model | `models/gemini-embedding-001` |
| Số lượng Crossref records | `24` (`max_results=24`) |
| Retrieval `top_k` | `4` |
| Freshness threshold | `180` ngày |
| Random seed | `42` |
| Baseline/corrupted/repaired collections | `papers-baseline`, `papers-corrupted`, `papers-repaired` |
| Ragas | Tắt mặc định; cả ba metrics files ghi `skipped` |

Không đưa API key hoặc nội dung `.env` vào báo cáo. Repository hiện chỉ có `.env.example`; không có `.env` được Git theo dõi.

### Lệnh cài đặt

```bash
uv sync
```

### Lệnh chạy

Baseline:

```bash
uv run python script/run_phase1.py
```

Corruption flow:

```bash
uv run python script/run_corruption_flow.py
```

### Kết quả tái hiện

| Lệnh | Trạng thái theo artifact | Thời điểm artifact gần nhất | Bằng chứng |
| --- | --- | --- | --- |
| Baseline pipeline | Có đủ artifact chính; cần rerun để kiểm tra portability | 2026-08-06 10:47 (mtime report) | `baseline_metrics.json`, `baseline_answers.json`, baseline quality/freshness, `phase1_report.md` |
| Corruption flow | Có đủ corrupted/repaired/comparison artifacts; cần rerun cùng judge mode | 2026-08-06 11:49 (mtime report) | `corruption_log.json`, corrupted/repaired results, `corruption_report.md` |

Các thời điểm trên là modification time của report, không phải timestamp do pipeline tự ghi. Nhóm chưa đánh dấu “tái hiện hoàn toàn” vì manifests đang giữ absolute paths của workspace khác.

## 5. Ingestion, cleaning và data contract

### Nguồn dữ liệu

| Thuộc tính | Giá trị |
| --- | --- |
| Source | Crossref REST API — `https://api.crossref.org/works` |
| Query | `agentic retrieval augmented generation large language model` |
| Filter đã ghi trong phase 1 report | `from-pub-date:2026-02-07,has-abstract:true` |
| Thời điểm lấy dữ liệu | Không được persist trực tiếp; raw/report artifacts được cập nhật ngày 2026-08-06 |
| Số item API / parsed raw / clean | `24 / 24 / 24` |
| Retry/backoff | Tối đa 5 lần, initial backoff 1 giây, tăng gấp đôi; retry cho exception, 429 và 5xx; timeout 30 giây |

### Raw và clean schema

| Trường | Kiểu dữ liệu | Bắt buộc? | Ý nghĩa | Xử lý khi thiếu/sai |
| --- | --- | --- | --- | --- |
| `paper_id` | string | Có | DOI, document identity ổn định | Loại record nếu rỗng; deduplicate theo ID |
| `title` | string | Có | Tiêu đề paper | Normalize whitespace; loại record nếu rỗng |
| `summary` | string | Có | Abstract đã bỏ JATS tags | Normalize; loại record nếu rỗng |
| `authors` | list[string] | Không | Danh sách tác giả | Default list rỗng; tạo `authors_joined` |
| `categories` | list[string] | Không | Subject/category từ Crossref | Default list rỗng; primary category là `uncategorized` |
| `published` | ISO date string | Không | Ngày xuất bản | Thử nhiều trường ngày; invalid/missing thành rỗng |
| `updated` | ISO date string | Không | Ngày indexed/deposited | Fallback về ngày published |
| `age_days` | integer/null | Dẫn xuất | Tuổi paper tại ngày chạy | Null nếu không parse được published |
| `summary_chars` | integer | Dẫn xuất | Độ dài summary | Tính lại từ summary |
| `text_for_embedding` | string | Dẫn xuất | Nội dung đưa vào embedding | Ghép title, summary, authors và categories |
| `abs_url`, `pdf_url`, `comment` | string | Không | Lineage/link và metadata | Default rỗng hoặc DOI URL |

### Quy tắc cleaning

| Quy tắc | Quality dimension | Record bị tác động trong baseline | Cách xác minh |
| --- | --- | ---: | --- |
| Lọc item API thiếu DOI/title/summary | Completeness/validity | 0 (`24 API items → 24 raw`) | So raw response với raw records |
| Normalize title/summary/authors/categories | Consistency | 24 được chuẩn hóa | Đọc `papers_clean.json` |
| Parse published/updated date | Validity/freshness | 24 rows được xử lý | Kiểm tra `published`, `updated`, `age_days` |
| Deduplicate theo `paper_id` | Uniqueness | 0 bị loại (`24 raw → 24 clean`) | Baseline quality: duplicate count 0 |
| Loại summary rỗng sau clean | Completeness | 0 | Baseline short-summary rows 0 |
| Sort theo published giảm dần | Consistency/reproducibility | 24 rows được sắp xếp | Đọc đầu/cuối clean artifact |

`paper_id` lấy trực tiếp từ DOI và được giữ xuyên raw, clean, index metadata và `ground_truth_doc_ids`. `text_for_embedding` có dạng `title + summary + Authors + Categories`. `age_days` là chênh lệch giữa run date và published date, được dùng cho freshness threshold 180 ngày.

## 6. Evaluation setup

| Thành phần | Cấu hình thực tế |
| --- | --- |
| Số câu hỏi | 24 |
| `question_type` | 8 `summary`, 8 `authors`, 8 `date` |
| Ground-truth document ID | DOI từ clean `paper_id`; mỗi câu hỏi có một `ground_truth_doc_ids` |
| Embedding model | `models/gemini-embedding-001` qua `GeminiEmbeddings` |
| Vector store/collections | Chroma: `papers-baseline`, `papers-corrupted`, `papers-repaired` |
| Retrieval `top_k` | 4 |
| LLM provider/model | Code default: Gemini / `gemini-2.5-flash`; runtime values chưa được persist |
| Test set dùng chung | `data/eval/test_set.json` |
| Answer metrics | Retrieval hit, token F1, judge accuracy/score; Ragas tắt mặc định |

Test set được tạo một lần từ baseline clean data và được cả `phase1.py` lẫn `corruption_flow.py` đọc từ cùng đường dẫn. Giữ nguyên câu hỏi, ground truth và DOI giúp chênh lệch phản ánh thay đổi của data/index thay vì thay đổi độ khó evaluation. Đây cũng là lý do repair được so sánh trực tiếp với đúng baseline.

## 7. Kết quả baseline

### Artifact checklist

| Artifact | Đường dẫn thực tế | Trạng thái | Ghi chú |
| --- | --- | --- | --- |
| Raw response/records | `data/raw/` | Có | 24 API items và 24 parsed records |
| Cleaned dataset | `data/clean/papers_clean.{csv,json}` | Có | 24 rows |
| Embedding manifest/index | `data/embeddings/papers_embeddings.json`, local `data/chroma/` | Một phần | Manifest 24 docs được Git theo dõi; `data/chroma/` tồn tại cục bộ nhưng bị `.gitignore` loại trừ và manifest chứa absolute path khác workspace |
| Evaluation set | `data/eval/test_set.json` | Có | 24 câu hỏi |
| Baseline answers/metrics | `data/results/baseline_answers.json`, `baseline_metrics.json` | Có | 24 answers |
| Quality/freshness | `data/quality/baseline_quality.json`, `freshness_report.json` | Có | Đều `PASS` |
| Baseline report | `data/reports/phase1_report.md` | Có | Khớp source/metrics/quality JSON |

### Baseline metrics

| Metric | Giá trị | Diễn giải |
| --- | ---: | --- |
| `retrieval_hit_rate` | 1.0 | 24/24 câu hỏi retrieve được DOI ground truth trong top 4 |
| `mean_token_f1` | 1.0 | Answer baseline khớp ground truth theo token overlap |
| `judge_accuracy` | 1.0 | 24/24 verdict correct, nhưng toàn bộ dùng fallback heuristic |
| `mean_judge_score` | 5 | Điểm fallback judge trung bình tối đa |
| Ragas | N/A | Bị skip vì `RUN_RAGAS` không bật |

## 8. Data quality và freshness

### Quality checks baseline

| Check | Quality dimension | Ngưỡng/kỳ vọng | Kết quả baseline | Bằng chứng |
| --- | --- | --- | --- | --- |
| `row_count_positive` | Availability | `row_count > 0` | PASS — 24 rows | `baseline_quality.json` |
| `paper_id_not_null_and_unique` | Completeness/uniqueness | Không null, unique | PASS — 0 duplicates | `baseline_quality.json` |
| `title_not_null` | Completeness | Tất cả title khác rỗng | PASS — 24/24 | `baseline_quality.json` |
| `summary_min_length` | Completeness/validity | Ít nhất 20 ký tự | PASS — 0 short summaries | `baseline_quality.json` |
| `freshness` | Timeliness | Không row nào quá 180 ngày | PASS — 0 stale rows | `baseline_quality.json` |

### Freshness

| Thuộc tính | Baseline | Corrupted | Repaired |
| --- | --- | --- | --- |
| Dataset đo | Clean dataframe | Corrupted dataframe | Repaired dataframe |
| Latest published | 2026-08-01 | 2026-07-10 | 2026-08-01 |
| Oldest published | 2026-02-12 | 2025-07-02 | 2026-02-12 |
| Stale rows | 0/24 | 3/23 | 0/24 |
| Threshold | 180 ngày | 180 ngày | 180 ngày |
| Trạng thái | PASS/Fresh | FAIL/Stale | PASS/Fresh |

Freshness được tính từ `age_days`, không suy ra từ thời điểm file được ghi. Corruption chủ động lùi ngày của 3 rows 400 ngày; repair clean lại raw snapshot nên phục hồi ngày nguồn.

## 9. Corruption scenarios và repair

| Corruption | Cách tạo | Record bị tác động | Quality signal kỳ vọng | Tác động thực tế | Cách repair |
| --- | --- | ---: | --- | --- | --- |
| Drop latest records | Loại 3 rows đầu sau khi sort published giảm dần | 3 | Row count/latest date giảm, retrieval miss | 9 misses cho q1–q9; latest lùi đến 2026-07-10 | Reload raw và clean lại |
| Blank summary | Gán summary rỗng | 3 | Summary-length fail, answer/index kém | 3 records bị blank; do một row được duplicate nên quality đếm 4 short rows | Reload raw và tái tạo text |
| Inject noise | Nối token noise vào summary | 3 | Semantic representation/answer giảm | Có log và nội dung corrupted; tác động riêng chưa được ablation | Reload raw và tái tạo text |
| Truncate title | Cắt title còn 12 ký tự | 3 | Search theo title giảm | DOI `10.21079/11681/50309` vừa blank vừa truncate, gây q19–q21 miss | Reload raw title |
| Make stale | Đặt published về run date trừ 400 ngày | 3 | Freshness fail | Stale rows `0 → 3`, oldest `2025-07-02` | Reload raw date và tính lại age |
| Add duplicate rows | Append 2 selected rows | 2 | Uniqueness fail | Duplicate count `0 → 2`; row total sau drop/add là 23 | Clean/deduplicate lại từ raw |

Corruption log:

- **Đường dẫn:** `data/results/corruption_log.json`.
- **Trạng thái:** Có.
- **Nội dung:** ghi đủ `type`, `count`, `paper_ids`, `total_rows_before=24`, `total_rows_after=23`.
- **Tính tái lập:** dùng random seed 42; các mutation được áp dụng đồng thời.

Repair không vá metrics hoặc sửa từng corrupted row. `corruption_flow.py` reload `data/raw/crossref_records.json`, gọi lại `build_clean_dataframe()`, ghi repaired CSV/JSON, build collection `papers-repaired`, rồi đánh giá bằng đúng test set cũ. Vì repaired quality, freshness, row count và retrieval/token F1 đều trở lại baseline, artifacts hỗ trợ kết luận rằng nguồn raw là recovery point hợp lệ.

## 10. So sánh baseline, corrupted và repaired

| Metric/signal | Baseline | Corrupted | Repaired | Delta do corruption | Delta repair | Mức phục hồi/nhận xét |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `retrieval_hit_rate` | 1.0 | 0.5 | 1.0 | -0.5 | +0.5 | Phục hồi 100% về baseline |
| `mean_token_f1` | 1.0 | 0.4364 | 1.0 | -0.5636 | +0.5636 | Phục hồi 100% về baseline |
| `judge_accuracy` | 1.0 | 0.4167 | 1.0 | -0.5833 | +0.5833 | Giá trị phục hồi; so sánh bị giới hạn bởi judge mode khác nhau |
| `mean_judge_score` | 5 | 2.6667 | 5 | -2.3333 | +2.3333 | Giá trị phục hồi; cùng giới hạn judge mode |
| Data quality | PASS | FAIL | PASS | 3/5 checks fail | 5/5 pass | Duplicate/short/stale đều về 0 |
| Freshness | PASS | FAIL | PASS | Stale `0 → 3` | Stale `3 → 0` | Phục hồi hoàn toàn |
| Row count | 24 | 23 | 24 | -1 net | +1 | Drop 3 rồi duplicate 2 |

Hai chuỗi nguyên nhân–bằng chứng:

1. Drop 3 latest DOI và làm hỏng record `10.21079/11681/50309` → q1–q9 và q19–q21 miss trong `corrupted_answers.json` → retrieval hit giảm từ 24/24 xuống 12/24; blank/noise/truncate đồng thời kéo token F1 từ 1.0 xuống 0.4364.
2. Reload cùng raw snapshot → repaired data trở lại 24 rows, duplicate/short/stale về 0 và quality/freshness `PASS` → retrieval hit và token F1 cùng trở lại 1.0.

Không thể tách chính xác phần suy giảm do từng corruption chỉ từ lần chạy hiện tại vì sáu scenario được áp dụng cùng lúc và có record chồng lặp. Các kết luận theo từng loại chỉ dùng khi có artifact trực tiếp (missed DOI, duplicate/short/stale signal); đánh giá causal riêng cần ablation run.

## 11. Vấn đề tích hợp quan trọng

### Artifact path không portable

- **Triệu chứng:** `persist_path` trong ba embedding manifests trỏ tới các thư mục tuyệt đối ngoài repository hiện tại; baseline còn trỏ tới repo `K3_Day10_Data-Pi_HoangNguyenPhong_2A202601077`, corrupted/repaired trỏ tới một workspace khác.
- **Nguyên nhân:** manifest persist absolute path tại thời điểm build và artifacts được tạo/di chuyển giữa nhiều workspace.
- **Cách xử lý hiện tại:** phát hiện qua audit manifests, không dùng path đó làm bằng chứng tái lập tuyệt đối; document manifests được Git theo dõi, còn Chroma data chỉ tồn tại cục bộ và phải được build lại sau khi clone.
- **Cách xử lý cần hoàn tất:** build lại cả ba index từ repo hiện tại và sửa manifest/index loader để lưu hoặc resolve relative path từ project root.
- **Cách xác minh:** kiểm tra collection count `24/23/24`, chạy semantic search/exact lookup cùng query trên ba collection, và xác nhận mọi resolved path nằm dưới `data/chroma/` của repo hiện tại.

### Judge mode không đồng nhất

- **Triệu chứng:** baseline có 24/24 `judge.reasoning` ghi fallback heuristic; corrupted/repaired có 0 fallback verdict.
- **Ảnh hưởng:** judge deltas có thể chứa cả ảnh hưởng của data và khác biệt evaluator.
- **Cách xử lý báo cáo:** công khai giới hạn và dùng retrieval hit, token F1, quality/freshness làm evidence chính.
- **Cách xử lý cần hoàn tất:** chạy lại cả ba trạng thái với cùng LLM judge hoặc cùng fallback mode, đồng thời ghi evaluator metadata vào metrics.

## 12. Giới hạn và hướng cải thiện

| Giới hạn hiện tại | Ảnh hưởng | Hướng cải thiện có thể kiểm chứng |
| --- | --- | --- |
| Absolute Chroma paths và `data/chroma/` bị Git bỏ qua | Clone mới không có persisted index dùng được ngay | Xem Chroma là artifact tái tạo; lưu relative path hoặc bỏ path khỏi manifest, rebuild ba collections và smoke test |
| Judge mode khác nhau giữa baseline và hai trạng thái sau | Hai judge metrics không hoàn toàn comparable | Khóa evaluator mode; rerun và so `judge.reasoning` 72 answers |
| Ragas bị skip | Chưa có faithfulness/context precision/recall | Bật `RUN_RAGAS=1`, chạy cùng config cho cả ba trạng thái |
| Sáu corruption chạy đồng thời | Không định lượng riêng impact từng scenario | Chạy ablation: mỗi lần chỉ bật một corruption, giữ seed/test set |
| Runtime provider/model và run timestamp không được persist | Khó audit chính xác môi trường tạo artifact | Ghi sanitized run metadata, config hash và timestamp vào reports |
| Crossref là nguồn sống | Refresh có thể thay đổi baseline | Giữ raw snapshot/hash; `REFRESH_SOURCE=false` khi comparison |
| Chưa có grader/integration tests tự động | Có thể bỏ sót mismatch report–artifact | Test schema, counts, ID lineage, collection count và report metrics |
| Demo agent artifact chính `agent_demo_answers.json` chưa thấy | Chưa chứng minh đầy đủ tool-using agent theo path cấu hình | Chạy phase1 và kiểm tra agent demo artifact đúng tên/path |

## 13. Checklist trước khi nộp

- [ ] Đã điền và xác nhận họ tên, MSSV, lớp và URL repository.
- [ ] Phân công theo vai trò khớp với đóng góp thực tế/Git của từng người.
- [ ] Hai lệnh pipeline đã được chạy lại trong chính phiên bản/repository dùng để nộp.
- [x] Baseline, corrupted và repaired dùng cùng `data/eval/test_set.json` gồm 24 câu hỏi.
- [x] Bảng metrics khớp ba file metrics và `corruption_report.md`.
- [x] Kết luận quality/freshness khớp các JSON trong `data/quality/`.
- [x] Có raw, clean, embedding manifests, answers, metrics, quality/freshness, corruption log và reports được Git theo dõi; Chroma index là artifact cục bộ cần tái tạo.
- [ ] Embedding manifests đã dùng đường dẫn portable thuộc repository hiện tại.
- [ ] Judge đã được chạy cùng một chế độ cho cả ba trạng thái hoặc giới hạn được giảng viên chấp nhận.
- [x] Đã tạo 5 file `individual_[MSSV].md` từ báo cáo cá nhân tổng hợp; từng thành viên vẫn cần tự xác nhận nội dung và cam kết.
- [ ] Đã chạy kiểm tra secret cuối cùng; repository hiện không theo dõi `.env`, nhưng nhóm vẫn cần audit trước khi push.
