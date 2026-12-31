# GSAP（本地内联副本）

- 版本：3.15.1（文件头版权与许可声明原样保留）
- 文件：`gsap.min.js`、`CustomEase.min.js`、`DrawSVGPlugin.min.js`，从仓库内参考副本
  `参考项目/GSAP-master/GSAP-master/dist/` 逐字节复制，未做修改
- 上游：GreenSock GSAP —— https://gsap.com
- 许可：https://gsap.com/standard-license

许可提醒：GSAP 标准许可**不允许**将 GSAP 用于与 Webflow 竞争的可视化搭建产品。
本项目只在构建视频时把 GSAP 内联进本地 HTML 场景，不对外分发可视化搭建产品。

说明：不使用 ScrambleTextPlugin（依赖 `Math.random`，乱序 seek 时帧不确定）；
场景每帧必须是时间 t 的纯函数。
