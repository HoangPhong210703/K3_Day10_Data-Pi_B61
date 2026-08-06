# BÁO CÁO THÀNH VIÊN 3 — CLEANING & CORRUPTION OWNER

## 1. Thông tin cá nhân

| Thông tin | Nội dung |
| --- | --- |
| Họ và tên | Trần Nguyễn Thế Nhật |
| MSSV | 2A202601155 |
| Khóa/Lớp | K3 |
| Tên nhóm | `K3_Day10_Data-Pi_B61` |
| Vai trò chính | Cleaning & corruption owner — schema, corruption, repair |
| Repository | `https://github.com/HoangPhong210703/K3_Day10_Data-Pi_B61` |
| Ngày hoàn thành | 2026-08-06 |

## 2. Vai trò và phạm vi công việc

### Phần việc sở hữu

| Module/deliverable | File/hàm phụ trách | Input nhận vào | Output bàn giao | Trạng thái |
| --- | --- | --- | --- | --- |
| Clean schema/model | `cleaning.py::build_clean_dataframe` | `list[PaperRecord]`, run date | Clean dataframe/CSV/JSON | Code và 24-row artifact đã có |
| Corruption có kiểm soát | `corruption.py::corrupt_clean_dataframe` | Clean dataframe | Corrupted dataframe + action log | Hoàn thành; có corrupted data và log |
| Repair data | Cleaning lại từ raw trong `corruption_flow.py` | Raw snapshot | Repaired clean CSV/JSON | Hoàn thành; repaired data khớp baseline signals |

### Việc hỗ trợ ngoài phạm vi chính

| Hoạt động | Thành viên/module được hỗ trợ | Kết quả |
| --- | --- | --- |
| Khóa clean contract | RAG/evaluation/observability | Có `paper_id`, title, summary, `age_days`, `text_for_embedding` |
| Review test-set rows | Evaluation owner | 24 câu hỏi hiện tại tham chiếu ID trong clean data |

## 3. Kết quả theo vai trò

| Nhiệm vụ đã thực hiện | File/hàm/artifact liên quan | Kết quả bàn giao | Cách xác minh |
| --- | --- | --- | --- |
| Normalize, parse date, dedupe DOI | `src/ingestion/cleaning.py` | 24 clean rows từ 24 raw rows | Đọc clean JSON/CSV; kiểm tra unique ID |
| Tạo embedding text và tuổi dữ liệu | `text_for_embedding`, `age_days` | Schema sẵn cho index/freshness | Kiểm tra cột trên sample row |
| Thiết kế 5 corruption scenario | `src/ingestion/corruption.py` | drop latest, blank summary, noise, truncate title, stale, duplicate + log | Chạy corruption flow và đọc log |

Output cụ thể: baseline 24 rows; corrupted 23 rows với 2 duplicate IDs, 4 short/blank summaries và 3 stale rows; repaired trở lại 24 rows và đưa cả ba lỗi về 0. `corruption_log.json` lưu loại lỗi, count và các DOI bị tác động.

## 4. Giải thích phần kỹ thuật đã thực hiện

### Vấn đề cần giải quyết

Tạo dữ liệu nhất quán cho index, đồng thời mô phỏng lỗi dữ liệu có thể audit để đo tác động và repair.

### Cách triển khai

Cleaning chuẩn hóa whitespace/list, parse timestamp, bỏ record thiếu trường cốt lõi, dedupe theo `paper_id`, tính `summary_chars`, `age_days` và ghép title/summary/authors/categories thành text. Corruption dùng seed 42 để tái lập; drop bản ghi mới, làm rỗng summary, chèn noise, cắt title, đổi ngày stale và thêm duplicate; sau đó cập nhật các cột dẫn xuất và ghi action log. Repair không sửa tay mà chạy cleaning lại từ raw.

### Input, output và contract

| Thành phần | Mô tả |
| --- | --- |
| Input | `PaperRecord` hoặc clean dataframe đúng schema |
| Output | Clean/corrupted/repaired dataframe và corruption log |
| Module phụ thuộc | `crossref.PaperRecord`, pandas, utils |
| Module sử dụng output | Index, test set, quality/freshness, pipelines |
| Điều kiện lỗi cần xử lý | Empty dataframe, ngày không hợp lệ, duplicate, text rỗng, stale record |

### Cách xác minh

```bash
uv run python script/run_corruption_flow.py
```

- **Kết quả mong đợi:** corrupted data khác baseline đúng theo log; repaired data tái tạo từ raw và khớp clean contract.
- **Kết quả thực tế:** log ghi 3 drop, 3 blank, 3 noise, 3 truncate, 3 stale và 2 duplicate. Corrupted quality/freshness `FAIL`; repair từ raw đưa quality/freshness về `PASS` và metrics về baseline.
- **Artifact/log:** `data/clean/`; sau khi chạy kiểm tra `data/results/corruption_log.json` và các clean file theo cấu hình.

## 5. Một quyết định kỹ thuật quan trọng

- **Bối cảnh:** corruption ngẫu nhiên có thể làm kết quả không tái lập.
- **Các phương án đã cân nhắc:** chọn ngẫu nhiên không seed; dùng seed cố định và log ID/action.
- **Phương án đã chọn:** `random.Random(42)` và ghi `paper_ids`, count, before/after.
- **Lý do:** cho phép chạy lại và nối từng lỗi với quality/metric.
- **Bằng chứng quyết định phù hợp:** code định nghĩa `_SEED = 42`; artifact log vẫn cần được sinh để xác nhận.

## 6. Một lỗi hoặc blocker đã xử lý

- **Triệu chứng/lỗi nguyên văn:** dữ liệu corrupted thay đổi title/summary nhưng `text_for_embedding` và `summary_chars` có thể giữ giá trị cũ.
- **Bước tái hiện:** mutate các cột nguồn rồi dùng dataframe để build index.
- **Nguyên nhân gốc:** cột dẫn xuất không tự cập nhật khi pandas cell thay đổi.
- **Cách xử lý:** tính lại `authors_joined`, `categories_joined`, `summary_chars`, `text_for_embedding` sau corruption.
- **Cách xác minh sau khi sửa:** so row bị corrupt với log và nội dung embedding text.
- **Điều học được:** mọi mutation phải duy trì invariants của schema.
- **Blocker còn lại:** impact đã được lượng hóa; cần chạy lại ba trạng thái với cùng judge mode và làm portable các embedding paths để tăng độ tin cậy/tái lập.

## 7. Hiểu biết về luồng end-to-end

Raw Crossref được clean thành schema ổn định và embedding text; index dùng chính text này. Test set nối câu hỏi với DOI đúng để chấm retrieval và câu trả lời. Quality kiểm tra tính đầy đủ/unique/độ dài, freshness xem `age_days`. Cùng test set giữ phép so sánh công bằng. Repair thành công khi clean lại raw tạo dữ liệu hợp lệ, index repaired độc lập, quality/freshness và metric tiến về baseline.

## 8. Phân tích kết quả

| Metric/signal | Baseline | Corrupted | Repaired | Nhận xét cá nhân |
| --- | ---: | ---: | ---: | --- |
| `retrieval_hit_rate` | 1.0 | 0.5 | 1.0 | Corruption làm mất một nửa retrieval hits; repair khôi phục |
| `mean_token_f1` | 1.0 | 0.4364 | 1.0 | Gói corruption làm answer quality giảm; chưa có ablation theo scenario |
| `judge_accuracy` | 1.0 | 0.4167 | 1.0 | Phục hồi; baseline dùng fallback nên chỉ tham khảo |
| `mean_judge_score` | 5 | 2.6667 | 5 | Phục hồi; judge mode không đồng nhất |
| Quality checks | PASS | FAIL | PASS | Duplicate `0 → 2 → 0`; short summary `0 → 4 → 0` |
| Freshness status | PASS | FAIL | PASS | Stale rows `0 → 3 → 0` |

1. Gói drop/blank/noise/truncate/duplicate/stale → corrupted quality `FAIL`, freshness `FAIL`, retrieval hit còn 0.5 và token F1 còn 0.4364; đây là tác động kết hợp.
2. Chạy lại cleaning từ raw → 24 rows hợp lệ, duplicate/short/stale đều về 0, retrieval hit và token F1 phục hồi về 1.0.

Drop latest records giải thích trực tiếp 9 misses vì loại các DOI có trong test set. Record `10.21079/11681/50309` bị đồng thời blank summary và truncate title giải thích thêm 3 misses. Chưa thể định lượng riêng noise hoặc từng mutation khác nếu không chạy ablation. Kết quả repair phù hợp kỳ vọng: repaired data và các metric trở lại đúng giá trị baseline.

## 9. Điều học được và hướng cải thiện

1. Clean schema là contract của mọi module downstream.
2. Corruption cần deterministic và có log.
3. Repair đúng nghĩa phải xuất phát từ nguồn tin cậy.

Nếu có thêm thời gian: bảo đảm các nhóm corruption chọn tập index không chồng lặp ngoài chủ đích và thêm thống kê filter/dedupe trong cleaning.

## 10. Cam kết của thành viên

- [ ] Nội dung phản ánh đúng phần việc và mức hiểu của tôi.
- [ ] Tôi có thể giải thích luồng end-to-end.
- [ ] Mọi kết luận có artifact hoặc metric đối chiếu.
- [ ] Tôi không nhận là thành công cho phần chưa kiểm chứng.
- [ ] Báo cáo không chứa secret.
- [ ] Báo cáo không sao chép nguyên văn báo cáo thành viên khác.

**Họ và tên:** Trần Nguyễn Thế Nhật

**Ngày xác nhận:** 2026-08-06
