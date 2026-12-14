# KPL 选手画像与对局推演实验室 (`kpl-profile`)

非商业开源电竞数据分析与赛前推演项目。基于腾讯 KPL 公开赛事接口，自动完成增量抓取、统计护栏校验、去共线联合评分、风格图谱、转会双重差分验证、版本照妖镜以及 BO1/BO5/BO7/BO9 全局 BP 与自由组队模拟，并输出单文件静态站点。

## 核心模块

1. **选手画像榜**：同位置横比综合评分（剔除版本强弱、对局时长与对手强度）、波动区间、5 维雷达图、同位置均值对比与 Top-3 打法平替 1v1 叠加。
2. **风格星图 & 院长榜**：按位置聚类（平均 ARI `0.985`）、可缩放拖拽的 2D 风格星图与「孤胆院长 vs 体系红利」象限。
3. **2026 转会验货机**：23 笔跨队转会双重差分（DiD）对比，区分换队起飞与水土不服。
4. **版本 & 体系照妖镜**：真假版本答案拆解 + 669 对高频双人英雄组合超额胜率。
5. **对局推演与组队模拟**：零穿越滚动样本外校准（1,317 局未来对局 AUC `60.0%`）、BO1/BO5/BO7/BO9 全局 BP 蒙特卡洛推演、自由五人组队与经济冲突体检、控龙与风暴龙王局节奏预测。

## 快速部署到网站（3 种方式）

### 方式 1：GitHub Pages + 每日自动增量更新（推荐）
1. 在 GitHub 新建仓库并推送本项目代码：
   ```bash
   git init
   git add .
   git commit -m "init kpl-profile v0.3"
   git branch -M main
   git remote add origin <你的仓库地址>
   git push -u origin main
   ```
2. 在仓库 `Settings → Pages` 中，将 **Source** 改为 **GitHub Actions**。
3. 进入仓库 `Actions → Autonomous KPL Update & Deploy`，点一次 **Run workflow** 即可完成首次构建上线；之后每天北京时间 04:00 自动增量拉取新比赛、重算模型、通过校验门禁后自动刷新网站。

### 方式 2：Vercel / Cloudflare Pages / Netlify 零配置静态托管
- 直接将 `dist/site/` 目录（核心就是单个自包含的 `index.html`）拖进 Cloudflare Pages / Netlify Drop，或在 Vercel 导入仓库并将 Output Directory 设为 `dist/site`，几秒即可上线。

### 方式 3：本地手动更新
```bash
pip install -r requirements.txt
PYTHONPATH=src python -m kpl_profile.cli update   # 增量抓取 + 重算 + 校验 + 生成 dist/site/index.html
PYTHONPATH=src pytest -v tests/                   # 运行全部 17 项统计护栏与校准测试
```

## 数据合规边界
- 仅使用公开赛事接口，严格串行限速（300ms/请求），仅用于非商业研究与个人学习。
- 仓库与发布产物**不包含任何逐局原始 JSON 或底层数据库**，仅发布代码、配置与聚合统计页面（详见 `NOTICE`）。
