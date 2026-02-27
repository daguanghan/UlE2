# Supabase 自托管（Docker）与邀请码流程

## 目录位置
- Docker 配置：`infra/supabase`
- 申请页：`/static/invite_apply.html`
- 审批页：`/static/invite_admin.html`
- 登录/激活页：`/static/auth.html`

## 第一步：填写 Gmail SMTP
打开 `infra/supabase/.env`，找到下面字段并替换：
- `SMTP_PASS=__FILL_GMAIL_APP_PASSWORD__` 替换为 Gmail App Password

说明：
- Gmail 必须启用两步验证，然后生成 App Password
- 发件邮箱固定为 `daguang.han@gmail.com`

## 第二步：启动 Supabase
```bash
cd infra/supabase
docker compose up -d
```

默认端口：
- Supabase API：`http://localhost:54321`
- Supabase DB：`localhost:54322`

## 第三步：启动本项目 API
确保 `.env` 已写入（自动完成）：
- `SUPABASE_URL`
- `SUPABASE_AUTH_URL`
- `SUPABASE_ANON_KEY`
- `SUPABASE_SERVICE_ROLE_KEY`
- `DATABASE_URL`
- `ADMIN_ACCESS_TOKEN`

启动：
```bash
uvicorn app.main:app --port 8000 --reload
```

## 第四步：邀请码流程验证
1) 用户提交申请：打开 `http://127.0.0.1:8000/static/invite_apply.html`
2) 管理员审批：打开 `http://127.0.0.1:8000/static/invite_admin.html`
   - 管理员 Token 读取 `.env` 中的 `ADMIN_ACCESS_TOKEN`
3) 被邀请用户收到邮件后，点击链接并打开 `http://127.0.0.1:8000/static/auth.html`
   - 设置密码完成激活

## 常见问题
- 收不到邮件：确认 Gmail App Password 是否正确，SMTP_HOST/PORT 是否为 smtp.gmail.com:587
- 邀请接口报错：确认 Supabase 服务已启动、`SUPABASE_SERVICE_ROLE_KEY` 已配置
- 审批页无数据：确认数据库连接 `DATABASE_URL` 指向 Supabase DB（54322）
