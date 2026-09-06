# Script thuyết trình — 3 phút

~450 từ, nhịp nói 150 từ/phút. Mốc thời gian để tự canh khi tập.
In đậm = chỗ nhấn giọng.

---

## [0:00 – 0:20] Mở — nói thẳng luận điểm

Đề tài của nhóm em không dừng ở việc làm chatbot trả lời được câu hỏi về bài báo khoa học.
Mục tiêu là **chứng minh một chuỗi nhân quả**: chất lượng dữ liệu nguồn quyết định chất lượng
retrieval, retrieval quyết định chất lượng câu trả lời. Và khi dữ liệu hỏng, hệ thống phải tự
phát hiện, tự phục hồi, và **đo được** mức phục hồi.

## [0:20 – 0:50] Ingestion — và điểm mấu chốt

Dữ liệu lấy từ **Crossref REST API**, truy vấn về agentic RAG và large language model, lọc chỉ lấy
bài **có abstract** và **xuất bản trong 180 ngày gần nhất** — thu về 24 bài.

Điểm quan trọng nhất ở đây: pipeline lưu lại **cả response thô của API lẫn danh sách record đã parse**
vào `data/raw`. Đây là **điểm phục hồi** — lát nữa nó là mấu chốt của cả bài.

## [0:50 – 1:20] Làm sạch và đánh index

Bước làm sạch bỏ bản ghi thiếu DOI, tiêu đề hoặc abstract; loại DOI trùng; rồi ghép tiêu đề, abstract,
tác giả và chủ đề thành trường `text_for_embedding`.

Trường này đi qua model embedding **`text-embedding-004` của Gemini**, rồi nạp vào **ChromaDB** với
khoảng cách cosine. Mỗi trạng thái dữ liệu có **collection riêng** — baseline, corrupted, repaired —
để việc so sánh về sau là **công bằng**.

## [1:20 – 1:50] Đo bằng gì

Để đo được, nhóm em sinh bộ test **tự động** từ 8 bài đầu, mỗi bài 4 dạng câu hỏi — nội dung, tác giả,
ngày xuất bản, chủ đề — tổng **24 câu**. Mỗi câu có sẵn đáp án đúng *và* ID tài liệu đúng cần truy xuất.

Từ đó đo bốn chỉ số: `retrieval_hit_rate` — top-4 có lấy đúng bài không; `token_f1` — độ trùng khớp
câu trả lời; và `judge_accuracy`, `judge_score` do một LLM chấm.

## [1:50 – 2:20] Quality gate — phần observability

Song song là **năm quality check**: dataset không rỗng; `paper_id` không null và không trùng; tiêu đề
không rỗng; abstract tối thiểu 20 ký tự; và **freshness** — không có bản ghi cũ hơn 180 ngày.

Đây là phần observability: bắt được dữ liệu xấu **trước khi** người dùng nhận một câu trả lời sai.

## [2:20 – 2:50] Thí nghiệm corruption và repair

Phần trọng tâm là một **thí nghiệm có kiểm soát**. Nhóm em cố ý phá dataset theo **seed cố định** để
tái lập được: xoá bài mới nhất, làm rỗng abstract, chèn nhiễu, cắt cụt tiêu đề, lùi ngày xuất bản 400
ngày, thêm bản ghi trùng.

Chạy lại **đúng bộ test cũ** — metric tụt, quality gate báo đỏ đúng những check tương ứng. Sau đó phục
hồi: dựng lại dataset **từ file raw đã lưu ở bước một**, không đụng vào bản đã hỏng. Chạy lại lần nữa —
metric quay về baseline.

## [2:50 – 3:00] Chốt

Kết luận: một hệ RAG đáng tin **không chỉ phụ thuộc vào model**. Nó phụ thuộc vào việc ta có giữ
artifact gốc để truy vết, có metric để phát hiện suy giảm, và có quality gate để chặn lỗi sớm hay không.

---

# Chuẩn bị hỏi đáp

Ba câu dễ bị hỏi nhất, và câu trả lời trung thực.

**1. "Repaired gần bằng baseline — có phải vì hai cái vốn giống nhau?"**

Đúng, và nên nói thẳng. Repaired được dựng lại từ **cùng file raw** với baseline, qua **cùng hàm
cleaning**, nên về bản chất hai dataset là một. Thí nghiệm này không chứng minh "thuật toán sửa lỗi
giỏi", mà chứng minh **artifact raw đủ để tái tạo toàn bộ dataset sạch** — đó mới là bài học data
engineering.

**2. "`retrieval_hit_rate` cao thì embedding tốt phải không?"**

Không hẳn. Bộ answerer có một đường tắt: nó bắt tiêu đề trong dấu nháy của câu hỏi rồi tra chính xác
theo tên, chèn kết quả lên đầu. Nên chỉ số này thực chất đo *"bài báo còn trong dataset và tiêu đề còn
nguyên vẹn hay không"*. Vẫn hợp lý với đề tài — corruption xoá bài và cắt tiêu đề nên chỉ số tụt đúng
lý do — nhưng **không phải thước đo thuần semantic search**.

**3. "Sao dùng Gemini embedding mà không phải MiniLM?"**

Xem phần Rủi ro ngay dưới — quyết định trước khi lên nói.

---

# ⚠ Rủi ro cần chốt trước khi trình bày

**`Guide.md` và `Rubric.md` (Mục 4 — 10 điểm) yêu cầu `sentence-transformers/all-MiniLM-L6-v2`,
nhưng code đang dùng Gemini `text-embedding-004`.** `sentence-transformers` có trong
`requirements.txt` nhưng không file nào import.

Hai lựa chọn, chọn một trước khi thuyết trình:

- **Đổi code sang MiniLM** — khớp rubric, và pipeline chạy được offline, không cần API key.
- **Giữ Gemini** và chủ động giải thích ngay ở phần index: "nhóm em dùng Gemini `text-embedding-004`
  thay cho MiniLM vì …" — nêu lý do thật.

Im lặng là phương án tệ nhất: người chấm mở Rubric mục 4 ra là thấy ngay.
