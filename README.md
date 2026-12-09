# Nội khoa theo ca

App ôn luyện trắc nghiệm Nội khoa theo chuỗi ca lâm sàng: 1000 câu hỏi, 200 ca, 10 chuyên khoa.
Mỗi người dùng đăng nhập bằng biệt danh, chuyên ngành và mã PIN, có hồ sơ tiến độ riêng và bảng xếp hạng chung.

## Lưu trữ hồ sơ lâu dài

Hồ sơ người dùng được lưu vào một kho GitHub riêng tư. Khai báo trong Streamlit (Settings > Secrets):

```toml
[github]
token = "github_pat_..."
repo = "drkhang178-lang/noikhoa-data"
branch = "main"
```

Token là fine-grained personal access token, chỉ cấp quyền cho kho `noikhoa-data`, quyền Contents: Read and write.
Nếu chưa khai báo, app vẫn chạy nhưng hồ sơ chỉ lưu tạm và mất khi app khởi động lại.

Chạy trên máy: `pip install -r requirements.txt` rồi `streamlit run app.py`.

*Design by Dr Khang*
