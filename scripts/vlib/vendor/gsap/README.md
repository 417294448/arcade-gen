# GSAP (local inlined copy)

- Version: 3.15.1 (copyright and license headers in the files are preserved verbatim)
- Files: `gsap.min.js`, `CustomEase.min.js`, `DrawSVGPlugin.min.js`, copied byte-for-byte
  from the in-repo reference copy under `参考项目/GSAP-master/GSAP-master/dist/` (unmodified)
- Upstream: GreenSock GSAP — https://gsap.com
- License: https://gsap.com/standard-license

License note: the GSAP standard license does **not** allow using GSAP in a visual no-code
builder that competes with Webflow. This project only inlines GSAP into local HTML scenes
while building videos and does not ship a visual builder product.

Note: ScrambleTextPlugin is not used (it relies on `Math.random`, which makes frames
non-deterministic under out-of-order seeks); every scene frame must be a pure function of t.
