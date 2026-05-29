# ShadowBuyer 下一步执行计划

最后更新：2026-05-26

本文件替代旧的“明天计划”。

## Phase 1 - 录制前稳定化

目标：准备好录制 2-3 分钟提交视频。

动作：

1. 打开 `demo/index.html`。
2. 运行 `python scripts\replay_demo.py`。
3. 展示 `docs/TECHNICAL_GAPS.md` 里的 live smoke receipt。
4. 展示已生成的 deck 和 cover。
5. 按 `docs/VIDEO_SCRIPT.md` 录制。

成功标准：

- 屏幕上不出现 secret。
- replay output 可见。
- Bright Data live preflight proof 可见。
- Booking dirty capture 被诚实说明。
- 口播清楚：源系统已支持价格、税费、库存、促销、取消/早餐/付款条件；本次录屏先展示最强的价格/税费透明度证据链。

## Phase 2 - 提交打包

目标：完成 lablab.ai 提交字段。

动作：

1. 用户确认后发布 public GitHub repo。
2. 用 GitHub Pages 或 Netlify 托管 `demo/index.html`。
3. 上传 `demo/shadowbuyer-cover.png`。
4. 上传 `demo/ShadowBuyer_Hackathon_Deck.pptx`。
5. 使用 `docs/SUBMISSION_ASSETS.md` 里的提交文案。
6. 上传最终视频。

## Phase 3 - 可选：更强 live proof

目标：如果时间允许，补一个 fresh clean live capture。

规则：

- 先试更稳定的 public hotel/travel 页面，再重试 Booking。
- Booking replay 保持为高价值 evidence package。
- 只有在提交资产稳定后再 retry Booking。
- dirty/failed sample 必须保持 dirty/failed。

## Phase 4 - 提交后技术加固

目标：把 `F:\booking` 已有的更多 Booking signals 迁移成黑客松 repo 的一键 demo。

动作：

1. 迁移或重写轻量 `inventory / availability` audit command。
2. 在 replay output 中增加 promotion、breakfast、cancellation、inventory lens。
3. 给 demo 页面增加一个可选截图或表格，展示 “beyond price” signals。
4. 不改变证据链硬规则：dirty 不变 clean，null 优于猜测。

## 不做

- 不做完整实时监控 SaaS。
- 不扩展成广义爬虫。
- 不做法律声明叙事。
- 小 clean target 没稳定前，不跑昂贵 multi-country capture。
- 提交前不做大范围架构重构。
