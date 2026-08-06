# BÁO CÁO THÀNH VIÊN 4 — RAG & AGENT OWNER

## 1. Thông tin cá nhân

| Thông tin | Nội dung |
| --- | --- |
| Họ và tên | Nguyễn Trọng Toàn |
| MSSV | 2A202601493 |
| Khóa/Lớp | K3 |
| Tên nhóm | `K3_Day10_Data-Pi_B61` |
| Vai trò chính | RAG & agent owner — Gemini Embeddings, Chroma, search, lookup |
| Repository | `https://github.com/HoangPhong210703/K3_Day10_Data-Pi_B61` |
| Ngày hoàn thành | 2026-08-06 |

## 2. Vai trò và phạm vi công việc

### Phần việc sở hữu

| Module/deliverable | File/hàm phụ trách | Input nhận vào | Output bàn giao | Trạng thái |
| --- | --- | --- | --- | --- |
| Embedding adapter | `retrieval/embeddings.py::GeminiEmbeddings` | Query/doc text | Dense vectors | Có ba manifests: 24/23/24 documents |
| Local vector index | `retrieval/index.py::LocalEmbeddingIndex` | Clean dataframe/settings | Chroma collection, search/lookup | Có ba collections; manifest paths chưa portable |
| QA retrieval | `retrieval/qa.py::answer_question` | Question + index | Answer, doc IDs, contexts | Có 24 answers cho mỗi trạng thái |
| Tool-using agent | `retrieval/agent.py` | Settings + index | Semantic search/exact lookup agent | Có `agent_demo_answers_test.json`; tên chưa khớp artifact chính trong config |

### Việc hỗ trợ ngoài phạm vi chính

| Hoạt động | Thành viên/module được hỗ trợ | Kết quả |
| --- | --- | --- |
| Review embedding contract | Cleaning owner | Xác nhận cần `paper_id`, title và `text_for_embedding` |
| Cung cấp retrieved IDs/contexts | Evaluation owner | Đủ dữ liệu để chấm retrieval hit và answer quality |

## 3. Kết quả theo vai trò

| Nhiệm vụ đã thực hiện | File/hàm/artifact liên quan | Kết quả bàn giao | Cách xác minh |
| --- | --- | --- | --- |
| Build/load index theo cấu hình | `LocalEmbeddingIndex.build/load` | Collection và manifest theo trạng thái | Chạy phase1, kiểm tra `data/embeddings/` |
| Semantic search và exact lookup | `search`, `lookup` | `SearchResult` hoặc record chính xác | Query một title/DOI mẫu |
| Agent bắt buộc dùng tool cho factual question | `build_agent` | Agent có hai tools và guardrail corpus | Chạy demo answers và xem tool output |

Output hiện tại gồm ba manifests/collections và 72 evaluation answers. Corrupted collection còn 23 documents, retrieval hit giảm từ 24/24 xuống 12/24 và repaired collection đưa kết quả trở lại 24/24. Các manifest vẫn chứa absolute paths từ hai workspace khác nên chưa portable.

## 4. Giải thích phần kỹ thuật đã thực hiện

### Vấn đề cần giải quyết

Biến clean corpus thành index semantic có thể tái lập, hỗ trợ cả truy hồi gần nghĩa lẫn tra cứu exact, rồi cung cấp ngữ cảnh có nguồn cho QA/agent.

### Cách triển khai

`GeminiEmbeddings` dùng model `models/gemini-embedding-001` để mã hóa document/query. Chroma lưu document cùng metadata `paper_id`, title; search chuyển distance thành score và trả `SearchResult`. Hai map theo lowercase DOI/title hỗ trợ exact lookup. Agent expose `semantic_search_papers` và `lookup_paper`, prompt yêu cầu gọi tool trước câu hỏi factual và thừa nhận khi corpus không hỗ trợ. Mỗi trạng thái phải dùng collection/path riêng.

### Input, output và contract

| Thành phần | Mô tả |
| --- | --- |
| Input | Clean dataframe có `paper_id`, title, `text_for_embedding`; query string |
| Output | Index manifest/collection, ranked results, answer + retrieved IDs/contexts |
| Module phụ thuộc | sentence-transformers, Chroma, LangChain LLM |
| Module sử dụng output | Evaluation, agent demo, reports |
| Điều kiện lỗi cần xử lý | Model/dependency thiếu, collection rỗng, metadata thiếu, LLM credential thiếu |

### Cách xác minh

```bash
uv run python script/run_phase1.py
```

- **Kết quả mong đợi:** embedding manifest và baseline collection tồn tại; semantic search, DOI/title lookup và agent trả kết quả có nguồn.
- **Kết quả thực tế:** `papers-baseline`, `papers-corrupted`, `papers-repaired` lần lượt có 24, 23, 24 documents. Retrieval hit `1.0 → 0.5 → 1.0`, token F1 `1.0 → 0.4364 → 1.0`.
- **Artifact/log:** embedding manifest, persisted Chroma directory, `data/results/*answers*.json` theo cấu hình.

## 5. Một quyết định kỹ thuật quan trọng

- **Bối cảnh:** semantic search tốt cho câu hỏi tự nhiên nhưng không tối ưu khi người dùng đã biết DOI/title.
- **Các phương án đã cân nhắc:** chỉ vector search; kết hợp vector search và exact lookup.
- **Phương án đã chọn:** cung cấp cả hai tools.
- **Lý do:** semantic search tăng recall, exact lookup giảm mơ hồ và hỗ trợ kiểm tra lineage.
- **Bằng chứng quyết định phù hợp:** `build_agent()` đăng ký hai tool; cần demo artifact để chứng minh hành vi thực tế.

## 6. Một lỗi hoặc blocker đã xử lý

- **Triệu chứng/lỗi nguyên văn:** embedding manifest có `persist_path` trỏ đến `C:\Users\Admin\Code\Github\K3_Day10_Data-Pi_HoangNguyenPhong_2A202601077\data\chroma`, không phải repository hiện tại.
- **Bước tái hiện:** đọc trường `persist_path` trong `data/embeddings/papers_embeddings.json`.
- **Nguyên nhân gốc:** artifact có khả năng được tạo/copy từ một workspace khác và lưu absolute path.
- **Cách xử lý:** chưa xử lý xong; build lại cả ba index trong repo hiện tại và ưu tiên lưu relative path hoặc resolve từ project root.
- **Những gì đã loại trừ:** manifest có đủ 24 documents và Chroma store hiện diện cục bộ; vấn đề là portability/provenance vì `data/chroma/` bị Git bỏ qua.
- **Bước tiếp theo:** rebuild cả ba collections, chạy cùng semantic/exact smoke test và kiểm tra document count 24/23/24.
- **Điều học được:** persisted artifact phải đúng dữ liệu và portable/reproducible trong chính repository nộp bài.

## 7. Hiểu biết về luồng end-to-end

Crossref → raw → clean/embedding text → Gemini vectors → Chroma. Test set chứa DOI đúng; evaluator so các retrieved IDs với DOI đó và so answer với ground truth. Quality đánh giá dataframe còn freshness tập trung vào tuổi bản ghi. Dùng cùng câu hỏi/ground truth giúp metric ba index có thể so sánh. Repair thành công khi index rebuilt từ repaired data và cùng query/test set cho kết quả/metric gần baseline.

## 8. Phân tích kết quả

| Metric/signal | Baseline | Corrupted | Repaired | Nhận xét cá nhân |
| --- | ---: | ---: | ---: | --- |
| `retrieval_hit_rate` | 1.0 | 0.5 | 1.0 | Hits `24 → 12 → 24` trên cùng 24 câu hỏi |
| `mean_token_f1` | 1.0 | 0.4364 | 1.0 | Corrupted contexts làm answer quality giảm mạnh |
| `judge_accuracy` | 1.0 | 0.4167 | 1.0 | Phục hồi; judge mode khác nhau nên chỉ bổ trợ |
| `mean_judge_score` | 5 | 2.6667 | 5 | Phục hồi; baseline dùng fallback heuristic |
| Quality checks | PASS | FAIL | PASS | Index phản ánh dữ liệu 24/23/24 rows |
| Freshness status | PASS | FAIL | PASS | Stale documents `0 → 3 → 0` |

1. Corruption làm corpus giảm còn 23 documents và biến đổi nội dung → retrieval hit giảm còn 0.5, token F1 còn 0.4364.
2. Build `papers-repaired` từ repaired data 24 rows → retrieval hit và token F1 trở lại 1.0.

Drop ba documents trong test set giải thích trực tiếp 9 retrieval misses; record vừa blank summary vừa truncate title giải thích thêm 3 misses. Tác động riêng của noise/truncate/blank không chồng lặp chưa được định lượng vì chưa có ablation. Ba collection tách biệt đã cho phép đo recovery cục bộ, nhưng clone mới phải rebuild vì `data/chroma/` bị Git bỏ qua và manifests dùng absolute paths.

## 9. Điều học được và hướng cải thiện

1. Metadata ID là cầu nối giữa vector retrieval và đánh giá.
2. Exact lookup bổ sung tốt cho semantic search.
3. Phải cô lập persisted collection giữa ba trạng thái.

Nếu có thêm thời gian: thêm smoke test tự động cho search/lookup, kiểm tra collection count khớp dataframe và đo latency/index size.

## 10. Cam kết của thành viên

- [ ] Nội dung phản ánh đúng phần việc và mức hiểu của tôi.
- [ ] Tôi có thể giải thích luồng end-to-end.
- [ ] Mọi kết luận có artifact hoặc metric đối chiếu.
- [ ] Tôi không nhận là thành công cho phần chưa kiểm chứng.
- [ ] Báo cáo không chứa secret.
- [ ] Báo cáo không sao chép nguyên văn báo cáo thành viên khác.

**Họ và tên:** Nguyễn Trọng Toàn

**Ngày xác nhận:** 2026-08-06
