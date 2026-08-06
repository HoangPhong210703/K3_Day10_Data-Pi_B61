# BÁO CÁO THÀNH VIÊN 5 — EVALUATION & OBSERVABILITY OWNER

## 1. Thông tin cá nhân

| Thông tin | Nội dung |
| --- | --- |
| Họ và tên | Nguyễn Đình Phúc |
| MSSV | 2A202601835 |
| Khóa/Lớp | K3 |
| Tên nhóm | `K3_Day10_Data-Pi_B61` |
| Vai trò chính | Evaluation & observability — test set, metrics, quality, freshness, reports |
| Repository | `https://github.com/HoangPhong210703/K3_Day10_Data-Pi_B61` |
| Ngày hoàn thành | 2026-08-06 |

## 2. Vai trò và phạm vi công việc

### Phần việc sở hữu

| Module/deliverable | File/hàm phụ trách | Input nhận vào | Output bàn giao | Trạng thái |
| --- | --- | --- | --- | --- |
| Evaluation set | `evaluation/testset.py::build_test_set` | Clean dataframe | `test_set.json` | Đã có 24 câu hỏi |
| Evaluation metrics | `evaluation/metrics.py::evaluate_pipeline` | Test set + index | Answers và metrics JSON | Có 24 answers/metrics cho mỗi trạng thái |
| Quality/freshness | `observability/quality.py` | Dataframe + settings | Quality/freshness JSON | Có đủ baseline/corrupted/repaired artifacts |
| Reporting | `observability/reporting.py` | Metrics/signals/source summary | Phase1/comparison Markdown | Có cả phase 1 và comparison report |

### Việc hỗ trợ ngoài phạm vi chính

| Hoạt động | Thành viên/module được hỗ trợ | Kết quả |
| --- | --- | --- |
| Khóa test set dùng chung | Integrator/RAG | 24 câu hỏi có ground truth và DOI, không đổi giữa ba trạng thái |
| Chuẩn bị evidence template | Toàn nhóm | Bốn metric + quality/freshness được đưa vào report generators |

## 3. Kết quả theo vai trò

| Nhiệm vụ đã thực hiện | File/hàm/artifact liên quan | Kết quả bàn giao | Cách xác minh |
| --- | --- | --- | --- |
| Sinh câu hỏi summary/author/date/category | `testset.py`, `data/eval/test_set.json` | 24 câu hỏi hiện có | Parse JSON, kiểm tra schema/ID |
| Tính retrieval hit, token F1, judge | `metrics.py`, `baseline_metrics.json`, `baseline_answers.json` | Baseline đạt 1.0/1.0/1.0/5 trên 24 mẫu | Đọc JSON; chạy corruption flow cho hai trạng thái còn lại |
| Kiểm tra row/ID/title/summary/freshness | `quality.py`, `baseline_quality.json`, `freshness_report.json` | 5/5 checks pass, 0 stale rows | Đối chiếu quality/freshness JSON |
| Sinh báo cáo từ số liệu | `reporting.py`, `phase1_report.md`, `corruption_report.md` | Hai report khớp metrics và observability JSON | Đối chiếu Markdown với JSON nguồn |

Output cụ thể: test set 24 câu hỏi được giữ cố định; ba bộ answers có 24 mẫu. Comparison report ghi metric và signal chuyển từ baseline `PASS`, xuống corrupted `FAIL`, rồi repaired `PASS`.

## 4. Giải thích phần kỹ thuật đã thực hiện

### Vấn đề cần giải quyết

Đo tác động dữ liệu lên retrieval/answer, đồng thời tạo quality/freshness signals và report có thể audit.

### Cách triển khai

Test set lấy tối đa 8 paper sạch, sinh ground truth từ trường thật và giữ DOI làm doc ID. Evaluation lưu câu trả lời, retrieved IDs/contexts, retrieval hit, token F1 và judge verdict; summary lấy trung bình, Ragas mặc định skip trừ khi bật. Quality kiểm tra row count, ID not-null/unique, title, summary tối thiểu và freshness. Report được sinh trực tiếp từ dictionaries/artifacts thay vì ghi tay.

### Input, output và contract

| Thành phần | Mô tả |
| --- | --- |
| Input | Clean/corrupted/repaired dataframe, cùng test set, index tương ứng |
| Output | Answers, metrics, quality/freshness JSON và Markdown reports |
| Module phụ thuộc | Retrieval QA/index, settings, datasets/Ragas/LLM tùy cấu hình |
| Module sử dụng output | Comparison report, group/individual report, demo |
| Điều kiện lỗi cần xử lý | Dưới 3 clean rows, empty answers, LLM judge unavailable, mismatch ground-truth IDs |

### Cách xác minh

```bash
uv run python script/run_phase1.py
uv run python script/run_corruption_flow.py
```

- **Kết quả mong đợi:** metrics/answers và signals/reports đủ cho baseline, corrupted, repaired; report khớp JSON.
- **Kết quả thực tế:** cùng 24 câu hỏi được dùng cho ba trạng thái. Retrieval/token F1 giảm `1.0/1.0 → 0.5/0.4364` rồi về `1.0/1.0`; corrupted quality/freshness `FAIL`, repaired `PASS`; comparison report khớp JSON.
- **Artifact/log:** `data/eval/test_set.json`; sau khi chạy kiểm tra `data/results/`, `data/quality/`, `data/reports/`.

## 5. Một quyết định kỹ thuật quan trọng

- **Bối cảnh:** nếu test set thay đổi giữa các trạng thái thì delta không còn phản ánh corruption.
- **Các phương án đã cân nhắc:** tạo lại câu hỏi cho mỗi dataset; khóa một test set từ baseline sạch.
- **Phương án đã chọn:** tái sử dụng `data/eval/test_set.json` cho cả ba index.
- **Lý do:** kiểm soát biến đánh giá và giữ ground truth doc IDs cố định.
- **Bằng chứng quyết định phù hợp:** cả hai pipeline truyền cùng `settings.paths.eval_testset` vào evaluator.

## 6. Một lỗi hoặc blocker đã xử lý

- **Triệu chứng/lỗi nguyên văn:** LLM evaluator có thể không khả dụng vì credential/provider.
- **Bước tái hiện:** gọi `_judge_answer()` khi `build_llm()` thất bại.
- **Nguyên nhân gốc:** judge phụ thuộc dịch vụ/model ngoài.
- **Cách xử lý:** fallback heuristic dựa trên token F1, đồng thời ghi reasoning rõ là fallback.
- **Cách xác minh sau khi sửa:** cả 24 baseline answers lưu `judge.reasoning = "Fallback heuristic judge used because the LLM evaluator was unavailable."`.
- **Điều học được:** fallback giúp pipeline tiếp tục nhưng phải được công khai, không coi như LLM judge thật.
- **Blocker còn lại:** phương pháp judge chưa đồng nhất: baseline có 24/24 fallback verdict, corrupted/repaired có 0 fallback verdict. Ragas chưa chạy, nên judge delta phải được diễn giải thận trọng hoặc chạy lại cùng một chế độ.

## 7. Hiểu biết về luồng end-to-end

Raw Crossref được clean và lập index; test set từ baseline clean cung cấp question, answer chuẩn và DOI chuẩn. Retrieval hit kiểm tra DOI có trong retrieved list; token F1 và judge kiểm tra answer. Quality phát hiện lỗi schema/nội dung còn freshness theo tuổi bản ghi. Cố định test set giúp đo đúng delta. Repair được xác nhận khi repaired answers/metrics, quality và freshness tiến gần baseline và comparison report khớp các JSON nguồn.

## 8. Phân tích kết quả

| Metric/signal | Baseline | Corrupted | Repaired | Nhận xét cá nhân |
| --- | ---: | ---: | ---: | --- |
| `retrieval_hit_rate` | 1.0 | 0.5 | 1.0 | Hits `24/24 → 12/24 → 24/24` |
| `mean_token_f1` | 1.0 | 0.4364 | 1.0 | Answer overlap giảm mạnh rồi phục hồi hoàn toàn |
| `judge_accuracy` | 1.0 | 0.4167 | 1.0 | Không so sánh tuyệt đối vì baseline dùng fallback |
| `mean_judge_score` | 5 | 2.6667 | 5 | Cùng giới hạn về judge mode |
| Quality checks | PASS | FAIL | PASS | Duplicate `0→2→0`, short summary `0→4→0` |
| Freshness status | PASS | FAIL | PASS | Stale rows `0→3→0`; threshold 180 ngày |

1. Corruption có log → duplicate/short/stale tăng `0/0/0 → 2/4/3`, quality/freshness `PASS → FAIL`, retrieval/token F1 giảm `1.0/1.0 → 0.5/0.4364`.
2. Repair từ raw → các lỗi về `0/0/0`, quality/freshness trở lại `PASS`, retrieval/token F1 về 1.0/1.0.

Drop 3 latest DOI giải thích trực tiếp q1–q9 miss; record `10.21079/11681/50309` vừa blank summary vừa truncate title giải thích q19–q21 miss. Không quy riêng phần giảm token F1 cho noise/blank/truncate nếu chưa chạy ablation. Repair phục hồi đúng kỳ vọng. Judge metrics không phải bằng chứng so sánh chính do baseline dùng fallback, còn corrupted/repaired không dùng fallback.

## 9. Điều học được và hướng cải thiện

1. Evaluation set phải có ground truth gắn với stable document ID.
2. Quality và freshness bổ sung cho metric agent, không thay thế nhau.
3. Fallback evaluator phải minh bạch để tránh success giả.

Nếu có thêm thời gian: thêm validation mọi ground-truth ID tồn tại trong baseline index, thống kê metric theo question type và sinh delta tự động trong comparison report.

## 10. Cam kết của thành viên

- [ ] Nội dung phản ánh đúng phần việc và mức hiểu của tôi.
- [ ] Tôi có thể giải thích luồng end-to-end.
- [ ] Mọi kết luận có artifact hoặc metric đối chiếu.
- [ ] Tôi không nhận là thành công cho phần chưa kiểm chứng.
- [ ] Báo cáo không chứa secret.
- [ ] Báo cáo không sao chép nguyên văn báo cáo thành viên khác.

**Họ và tên:** Nguyễn Đình Phúc

**Ngày xác nhận:** 2026-08-06
