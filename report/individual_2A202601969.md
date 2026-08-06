# BÁO CÁO THÀNH VIÊN 2 — INGESTION OWNER

## 1. Thông tin cá nhân

| Thông tin | Nội dung |
| --- | --- |
| Họ và tên | Nguyễn Văn Đạt |
| MSSV | 2A202601969 |
| Khóa/Lớp | K3 |
| Tên nhóm | `K3_Day10_Data-Pi_B61` |
| Vai trò chính | Ingestion owner — Crossref và raw lineage |
| Repository | `https://github.com/HoangPhong210703/K3_Day10_Data-Pi_B61` |
| Ngày hoàn thành | 2026-08-06 |

## 2. Vai trò và phạm vi công việc

### Phần việc sở hữu

| Module/deliverable | File/hàm phụ trách | Input nhận vào | Output bàn giao | Trạng thái |
| --- | --- | --- | --- | --- |
| Fetch Crossref có retry | `crossref.py::_get_with_retry`, `fetch_source_records` | Query/filter/max results | Raw API response và raw records | Code và artifact đã có |
| Parse payload/schema | `PaperRecord`, `parse_crossref_payload` | Crossref JSON | Danh sách record chuẩn hóa | Đã có 24 records |
| Raw lineage/reload | `load_raw_records` | `crossref_records.json` | `PaperRecord` cho baseline/repair | Repair đã reload raw và khôi phục 24 rows |

### Việc hỗ trợ ngoài phạm vi chính

| Hoạt động | Thành viên/module được hỗ trợ | Kết quả |
| --- | --- | --- |
| Bàn giao raw schema và sample DOI | Cleaning/RAG/evaluation | `paper_id` ổn định từ DOI, dữ liệu raw có thể truy vết |
| Bảo vệ baseline snapshot | Pipeline integrator | Corruption flow reload raw cũ, không fetch nguồn mới |

## 3. Kết quả theo vai trò

| Nhiệm vụ đã thực hiện | File/hàm/artifact liên quan | Kết quả bàn giao | Cách xác minh |
| --- | --- | --- | --- |
| Trích title, abstract, author, ngày, URL/PDF | `src/ingestion/crossref.py` | `PaperRecord` thống nhất | Đọc `data/raw/crossref_records.json` |
| Lọc record thiếu DOI/title/summary | `parse_crossref_payload` | Raw records đủ trường cốt lõi | So raw API items với raw records và ghi count |
| Lưu snapshot nguồn | `data/raw/*.json` | 24 raw records hiện có | Parse JSON; kiểm tra `paper_id` mẫu `10.2118/234689-pa` |

Output cụ thể: raw snapshot 24 records được dùng chung cho baseline và repair. Repaired data trở lại 24 rows, 0 duplicate, 0 short summary, 0 stale rows và khôi phục retrieval/token F1 về 1.0.

## 4. Giải thích phần kỹ thuật đã thực hiện

### Vấn đề cần giải quyết

Biến payload Crossref không đồng nhất thành schema ổn định, có retry và lưu nguyên nguồn để audit/repair.

### Cách triển khai

Request dùng timeout 30 giây, tối đa 5 lần và exponential backoff cho lỗi mạng/429/5xx. Parser ưu tiên nhiều trường ngày, bỏ JATS tags trong abstract, chuẩn hóa author/category, lấy DOI làm `paper_id`, bỏ record thiếu DOI/title/summary và lưu cả payload lẫn records đã parse.

### Input, output và contract

| Thành phần | Mô tả |
| --- | --- |
| Input | Crossref payload `message.items` hoặc raw records JSON |
| Output | `PaperRecord(paper_id, title, summary, authors, categories, published, ...)` |
| Module phụ thuộc | `core.config`, `core.utils`, Crossref API |
| Module sử dụng output | `cleaning.py`, `phase1.py`, `corruption_flow.py` |
| Điều kiện lỗi cần xử lý | Timeout, 429/5xx, payload thiếu field, ngày thiếu tháng/ngày |

### Cách xác minh

```bash
uv run python script/run_phase1.py
```

- **Kết quả mong đợi:** raw response/records đọc được và lineage DOI xuyên raw → clean → index.
- **Kết quả thực tế:** raw JSON có 24 records; corrupted data giảm còn 23 rows do drop 3 rồi thêm 2 duplicate; reload raw khôi phục repaired data về 24 rows và toàn bộ quality/freshness checks `PASS`.
- **Artifact/log:** `data/raw/crossref_response.json`, `data/raw/crossref_records.json`.

## 5. Một quyết định kỹ thuật quan trọng

- **Bối cảnh:** cần document identity ổn định và repair không lệ thuộc dữ liệu vừa fetch.
- **Các phương án đã cân nhắc:** sinh ID theo vị trí/title; dùng DOI từ nguồn.
- **Phương án đã chọn:** DOI làm `paper_id`, lưu raw snapshot.
- **Lý do:** DOI ổn định, truy vết được, dùng làm ground-truth doc ID và exact lookup.
- **Bằng chứng quyết định phù hợp:** cùng `paper_id` xuất hiện trong raw, clean và `ground_truth_doc_ids` của test set.

## 6. Một lỗi hoặc blocker đã xử lý

- **Triệu chứng/lỗi nguyên văn:** các item Crossref có cấu trúc ngày/author/abstract không đồng nhất; một số item thiếu trường bắt buộc.
- **Bước tái hiện:** đọc `message.items` và truy cập trực tiếp một khóa duy nhất.
- **Nguyên nhân gốc:** schema API có nhiều biến thể và trường tùy chọn.
- **Cách xử lý:** helper ưu tiên nhiều trường ngày, default danh sách rỗng, normalize text và lọc record không đủ DOI/title/summary.
- **Cách xác minh sau khi sửa:** raw records JSON parse thành 24 `PaperRecord` hợp lệ.
- **Điều học được:** ingestion phải bảo vệ downstream khỏi biến thể của nguồn nhưng vẫn giữ raw evidence.
- **Blocker còn lại:** lineage đã được chứng minh bằng repaired artifacts, nhưng cả ba embedding manifests vẫn chứa absolute paths của workspace khác nên cần build lại tại repo hiện tại.

## 7. Hiểu biết về luồng end-to-end

Crossref tạo raw snapshot; parser dựng `PaperRecord`; cleaning chuẩn hóa/dedupe và tạo `text_for_embedding`; Gemini Embeddings/Chroma xây index. Test set dùng DOI trong `ground_truth_doc_ids` để chấm retrieval hit và dùng ground truth để chấm F1/judge. Quality kiểm tra tính hợp lệ của tập dữ liệu, freshness theo `age_days`. Dùng cùng test set giúp cô lập ảnh hưởng corruption. Repair phải reload đúng raw snapshot, clean/build/evaluate lại và chứng minh metric/signal gần baseline.

## 8. Phân tích kết quả

| Metric/signal | Baseline | Corrupted | Repaired | Nhận xét cá nhân |
| --- | ---: | ---: | ---: | --- |
| `retrieval_hit_rate` | 1.0 | 0.5 | 1.0 | Gói corruption làm mất 12/24 hits; drop 3 DOI giải thích trực tiếp 9 misses |
| `mean_token_f1` | 1.0 | 0.4364 | 1.0 | Dữ liệu nguồn sạch giúp answer quality phục hồi |
| `judge_accuracy` | 1.0 | 0.4167 | 1.0 | Phục hồi; lưu ý baseline dùng fallback judge |
| `mean_judge_score` | 5 | 2.6667 | 5 | Không so sánh tuyệt đối vì chế độ judge khác nhau |
| Quality checks | PASS | FAIL | PASS | Rows `24 → 23 → 24`; duplicates `0 → 2 → 0` |
| Freshness status | PASS | FAIL | PASS | Stale rows `0 → 3 → 0` |

1. Drop 3 latest records và đổi 3 ngày thành stale → corrupted rows còn 23, latest date lùi từ `2026-08-01` xuống `2026-07-10`, stale rows tăng `0 → 3`, retrieval hit giảm `1.0 → 0.5`.
2. Reload đúng raw snapshot → repaired rows/date/lineage trở lại baseline, freshness `PASS` và retrieval hit trở lại 1.0.

Điểm nổi bật nhất của vai trò ingestion là raw snapshot cho phép repair mà không fetch nguồn mới, giữ phép so sánh trên cùng nguồn và test set.

## 9. Điều học được và hướng cải thiện

1. Raw snapshot là điểm phục hồi và bằng chứng lineage.
2. Retry cần giới hạn, timeout và xử lý mã lỗi có chủ đích.
3. ID nguồn ổn định nối ingestion với RAG evaluation.

Nếu có thêm thời gian: ghi thống kê số item bị loại theo từng lý do và test parser bằng payload thiếu/biến thể trường.

## 10. Cam kết của thành viên

- [ ] Nội dung phản ánh đúng phần việc và mức hiểu của tôi.
- [ ] Tôi có thể giải thích luồng end-to-end.
- [ ] Mọi kết luận có artifact hoặc metric đối chiếu.
- [ ] Tôi không nhận là thành công cho phần chưa kiểm chứng.
- [ ] Báo cáo không chứa secret.
- [ ] Báo cáo không sao chép nguyên văn báo cáo thành viên khác.

**Họ và tên:** Nguyễn Văn Đạt

**Ngày xác nhận:** 2026-08-06
