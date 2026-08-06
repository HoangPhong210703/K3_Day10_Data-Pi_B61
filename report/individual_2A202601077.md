# BÁO CÁO THÀNH VIÊN 1 — PIPELINE INTEGRATOR

## 1. Thông tin cá nhân

| Thông tin | Nội dung |
| --- | --- |
| Họ và tên | Hoàng Nguyễn Phong |
| MSSV | 2A202601077 |
| Khóa/Lớp | K3 |
| Tên nhóm | `K3_Day10_Data-Pi_B61` |
| Vai trò chính | Pipeline integrator — cấu hình, orchestration, release |
| Repository | `https://github.com/HoangPhong210703/K3_Day10_Data-Pi_B61` |
| Ngày hoàn thành | 2026-08-06 |

## 2. Vai trò và phạm vi công việc

### Phần việc sở hữu

| Module/deliverable | File/hàm phụ trách | Input nhận vào | Output bàn giao | Trạng thái |
| --- | --- | --- | --- | --- |
| Cấu hình và contract đường dẫn | `src/core/config.py` | Biến môi trường, project path | `Settings`, đường dẫn artifact tách biệt | Code đã có; cần xác minh runtime |
| Baseline orchestration | `src/pipelines/phase1.py::main` | Raw snapshot/cấu hình | Clean data, index, metrics, quality, report, demo answers | Có đủ artifact baseline; cần xác minh lại đường dẫn index |
| Corruption/repair orchestration | `src/pipelines/corruption_flow.py::main` | Baseline metrics, raw snapshot, test set | Corrupted/repaired artifacts, comparison report | Có đủ artifact và comparison report |
| Entrypoint tái lập | `script/run_phase1.py`, `script/run_corruption_flow.py` | Môi trường đã cài dependency | Hai lệnh chạy end-to-end | Có output cả hai flow; manifest path chưa portable |

### Việc hỗ trợ ngoài phạm vi chính

| Hoạt động | Thành viên/module được hỗ trợ | Kết quả |
| --- | --- | --- |
| Khóa contract và điều phối handoff | Thành viên 2–5 | Chuỗi raw → clean → index/test set → metrics/report được nối trong pipeline |
| Rà soát tách artifact | RAG, evaluation, observability | Baseline/corrupted/repaired dùng đường dẫn riêng trong cấu hình |

## 3. Kết quả theo vai trò

| Nhiệm vụ đã thực hiện | File/hàm/artifact liên quan | Kết quả bàn giao | Cách xác minh |
| --- | --- | --- | --- |
| Điều phối baseline theo đúng thứ tự phụ thuộc | `src/pipelines/phase1.py` | Luồng raw → clean → index → test set → evaluate → quality/freshness → report | `uv run python script/run_phase1.py` |
| Điều phối corruption và repair từ raw | `src/pipelines/corruption_flow.py` | Luồng corrupt → rebuild/evaluate → reload raw/clean → rebuild/evaluate → compare | `uv run python script/run_corruption_flow.py` |
| Kiểm tra điều kiện đầu vào | `baseline_metrics.exists()` | Dừng sớm nếu chạy corruption trước baseline | Xóa/đổi tên metrics trong bản thử nghiệm rồi chạy; phải nhận `RuntimeError` |

Output cụ thể đã có gồm metrics/answers, quality/freshness cho ba trạng thái và comparison report. Corruption làm retrieval hit giảm 50 điểm phần trăm và token F1 giảm 0.5636; repair khôi phục cả hai về 1.0. Điểm chưa hoàn tất là tính portable của embedding manifests và tính đồng nhất của judge.

## 4. Giải thích phần kỹ thuật đã thực hiện

### Vấn đề cần giải quyết

Ghép các module độc lập thành quy trình tái lập, giữ đúng dependency và không để dữ liệu corrupted ghi đè baseline.

### Cách triển khai

`phase1.main()` ưu tiên raw snapshot sẵn có khi không bật refresh, sau đó clean, build index, cố định test set, đánh giá, chạy quality/freshness và sinh report. `corruption_flow.main()` yêu cầu baseline tồn tại, tạo corrupted dataset/index riêng, đánh giá trên test set cũ, rồi repair bằng cách clean lại chính raw snapshot và so sánh ba trạng thái.

### Input, output và contract

| Thành phần | Mô tả |
| --- | --- |
| Input | `Settings`, raw records JSON, test set cố định, baseline metrics |
| Output | Metrics/answers, quality/freshness, embeddings và Markdown reports theo từng trạng thái |
| Module phụ thuộc | Toàn bộ `ingestion`, `retrieval`, `evaluation`, `observability` |
| Module sử dụng output | Reporting, demo và báo cáo nhóm/cá nhân |
| Điều kiện lỗi cần xử lý | Thiếu baseline, dependency/model/API credential, schema không khớp, artifact thiếu |

### Cách xác minh

```bash
uv run python script/run_phase1.py
uv run python script/run_corruption_flow.py
```

- **Kết quả mong đợi:** đủ metrics, answers, quality/freshness và reports cho ba trạng thái.
- **Kết quả thực tế:** cả hai entrypoint đã để lại artifact chính. Corrupted metrics giảm xuống `0.5/0.4364/0.4167/2.6667`, quality/freshness `FAIL`; repaired metrics trở về `1.0/1.0/1.0/5`, quality/freshness `PASS`.
- **Artifact/log:** kiểm tra dưới `data/results/`, `data/quality/`, `data/reports/`.

## 5. Một quyết định kỹ thuật quan trọng

- **Bối cảnh:** repair phải có khả năng tái lập và comparison phải công bằng.
- **Các phương án đã cân nhắc:** sửa trực tiếp corrupted rows; hoặc dựng lại clean data từ raw snapshot.
- **Phương án đã chọn:** clean lại từ cùng raw snapshot và dùng lại cùng test set.
- **Lý do:** tránh sửa tay, giữ lineage và cô lập ba trạng thái.
- **Bằng chứng quyết định phù hợp:** `corruption_flow.py` gọi lại `load_raw_records()` và `build_clean_dataframe()` cho repaired data; cần metrics cuối để xác nhận mức phục hồi.

## 6. Một lỗi hoặc blocker đã xử lý

- **Triệu chứng/lỗi nguyên văn:** `Baseline metrics not found. Run script/run_phase1.py before the corruption flow.`
- **Lệnh hoặc bước tái hiện:** chạy corruption flow khi chưa có `data/results/baseline_metrics.json`.
- **Nguyên nhân gốc:** comparison cần mốc baseline nhưng artifact chưa tồn tại.
- **Cách xử lý:** thêm/giữ precondition dừng sớm và yêu cầu chạy baseline trước.
- **Cách xác minh sau khi sửa:** chạy baseline, kiểm tra file metrics, rồi mới chạy corruption flow.
- **Điều học được:** orchestration phải kiểm tra dependency bằng artifact, không dựa vào giả định.
- **Phạm vi bị ảnh hưởng hiện tại:** precondition đã được xử lý; artifact comparison hiện tồn tại.
- **Bước tiếp theo:** chạy lại trong repo hiện tại để loại absolute paths và dùng cùng chế độ judge cho cả ba trạng thái.

## 7. Hiểu biết về luồng end-to-end

Crossref được parse thành raw `PaperRecord`; cleaning chuẩn hóa, dedupe và tạo `text_for_embedding`; Gemini Embeddings tạo vector và Chroma lưu index. Test set gắn mỗi câu hỏi với `ground_truth` và `ground_truth_doc_ids`; retrieval hit đo ID đúng có nằm trong kết quả, còn token F1/judge đo chất lượng câu trả lời. Quality kiểm tra cấu trúc/nội dung như ID unique và summary đủ dài, còn freshness đo tuổi dữ liệu. Ba trạng thái phải dùng cùng test set để chênh lệch phản ánh corruption/repair thay vì đổi câu hỏi. Repair chỉ thành công khi repaired data, quality/freshness và bốn metric trở về gần baseline, có report khớp artifact.

## 8. Phân tích kết quả

| Metric/signal | Baseline | Corrupted | Repaired | Nhận xét cá nhân |
| --- | ---: | ---: | ---: | --- |
| `retrieval_hit_rate` | 1.0 | 0.5 | 1.0 | Corruption làm mất 12/24 hits; repair khôi phục 24/24 |
| `mean_token_f1` | 1.0 | 0.4364 | 1.0 | Giảm 0.5636 rồi phục hồi hoàn toàn |
| `judge_accuracy` | 1.0 | 0.4167 | 1.0 | Phục hồi, nhưng baseline dùng fallback còn hai trạng thái sau không dùng |
| `mean_judge_score` | 5 | 2.6667 | 5 | Cùng giới hạn không đồng nhất judge |
| Quality checks | PASS | FAIL | PASS | Corrupted fail unique ID, summary length và freshness |
| Freshness status | PASS | FAIL | PASS | Stale rows `0 → 3 → 0` |

1. Gói corruption gồm drop/blank/noise/truncate/stale/duplicate → quality/freshness chuyển `PASS → FAIL`, retrieval hit `1.0 → 0.5`, token F1 `1.0 → 0.4364`; lần chạy hiện tại chưa tách riêng đóng góp của từng scenario.
2. Reload cùng raw snapshot và clean/build/evaluate lại → duplicate/short/stale về 0, quality/freshness `PASS`, retrieval hit và token F1 trở lại 1.0.

Drop ba latest records giải thích trực tiếp 9 misses q1–q9 vì các DOI bị xóa nằm trong test set. Record `10.21079/11681/50309` vừa blank summary vừa truncate title giải thích thêm 3 misses q19–q21. Không tách riêng tác động của noise hoặc các scenario còn lại nếu chưa chạy ablation. Judge metrics cũng chỉ là bằng chứng bổ sung do ba trạng thái không dùng cùng chế độ judge.

## 9. Điều học được và hướng cải thiện

1. Pipeline đáng tin cậy cần contract và dependency rõ giữa artifact.
2. Báo cáo chỉ có giá trị khi sinh từ output thật.
3. Cô lập index/path giúp so sánh RAG công bằng.

Nếu có thêm thời gian: bổ sung integration test kiểm tra đủ artifact, schema và tính nhất quán report–JSON sau mỗi entrypoint.

## 10. Cam kết của thành viên

- [ ] Nội dung phản ánh đúng phần việc và mức hiểu của tôi.
- [ ] Tôi có thể giải thích luồng end-to-end.
- [ ] Mọi kết luận có artifact hoặc metric đối chiếu.
- [ ] Tôi không nhận là thành công cho phần chưa kiểm chứng.
- [ ] Báo cáo không chứa secret.
- [ ] Báo cáo không sao chép nguyên văn báo cáo thành viên khác.

**Họ và tên:** Hoàng Nguyễn Phong

**Ngày xác nhận:** 2026-08-06
