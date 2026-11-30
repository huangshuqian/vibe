# 精选 Remotion 动效原语参考配方（v2.3 · 角色保底 × Ceiling 工具箱）

提炼并重构自 `claude-motion`、`Remocn`、`iart-ai/kinetic-typography-skills` 与 `remotion-dev/skills`。全部兼容中文离线字体与 30fps/60fps 确定性渲染。

---

## 0. 角色 → 入场演出窗保底映射（彻底告别 PPT 0 帧闪现）

遵循 `SKILL.md` Floor #3（**入场演出窗** 与 **阅读稳固窗** 分离，窗长以 Floor #3 为准），禁止全片正文统一第 0 帧瞬间静态出现。下表帧数是各原语的推荐配方，落在 Floor #3 的入场窗内：

| 镜头角色 | 入场演出窗推荐原语 | 阅读稳固窗（剩余时长）纪律 |
|---|---|---|
| **冷开场钩子 / 设问** | `EditorialMask`（8–10f）或 `WordPushRow`（先抛前提，再推核心疑问） | 像素稳固零位移，背景光缝/几何做极缓 Ambient 运动 |
| **`impact` 重拍 / 术语砸屏** | `EditorialSlam`（5–6f 锐利收束 + 速度残影）或极简硬切 + 1.02→1.00 字距收拢 | 稳固定格，仅在 Drop 首拍给 `ClimaxOnlyCamera` 6f 阻尼冲击 |
| **反转推翻（如“错。”“其实…”）** | 上镜关键词划线/退暗 + `EditorialSlam` / `DiagonalLightSplit` 斜切切换 | 稳固聚焦单一核心词，绝不叠加多余干扰线 |
| **常规叙述句（单行 / 双行）** | `EditorialMask`（8–12f 基线抽出，双行可错开 4–6f 按语义节奏依次抽出） | 像素完全稳固，0° 零旋转，严禁随底鼓高频抖动 |
| **行动便签 / 总结卡片** | `AbsoluteRackFocus`（10–14f 绝对定位切焦，配合毛玻璃细边卡顺滑落定） | 前景卡片清晰稳固，背景退焦不抢眼 |
| **风暴眼 / 结尾冻结** | 允许克制淡入或瞬切纯暗，留足呼吸感；冻结段按分镜锁定静态 | 严格保持静默克制 |

---

## 1. `EditorialMask` — 零切字基线遮罩抽出（源自 `claude-motion` `Mask`）

**适用**：主标题、观点句、冷静叙事入场。通过 `padding/margin` 负向补偿为中文顶笔与下伸留出安全裕量，外层始终占据最终盒位（**0 跳位**）。

```tsx
export const EditorialMask: React.FC<{
  frame: number;
  startFrame: number;
  duration?: number;
  tiltDeg?: number;
  style?: React.CSSProperties;
  children: React.ReactNode;
}> = ({ frame, startFrame, duration = 10, tiltDeg = 2.8, style, children }) => {
  const k = interpolate(frame, [startFrame, startFrame + duration], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.bezier(0.16, 1, 0.3, 1),
  });
  return (
    <span
      style={{
        display: "inline-block",
        overflow: "hidden",
        verticalAlign: "bottom",
        padding: "0.10em 0.08em 0.22em",
        margin: "-0.10em -0.08em -0.22em",
      }}
    >
      <span
        style={{
          display: "inline-block",
          transform: `translate3d(0, ${((1 - k) * 116).toFixed(2)}%, 0) rotate(${((1 - k) * tiltDeg).toFixed(2)}deg)`,
          transformOrigin: "0% 100%",
          opacity: frame < startFrame ? 0 : 1,
          ...style,
        }}
      >
        {children}
      </span>
    </span>
  );
};
```

---

## 2. `WordPushRow` — 行内顺序接续零瞬移推进（源自 `Remocn` `WordPush`）

**适用**：前导词先出现，数拍后核心大字紧跟其后（如「改变不了思考方式，」→「就去重写潜意识。」或单行拆词重音）。
**核心原理**：整行内部所有分段从第 0 帧即挂载占位（未到入场帧设为 `visibility: "hidden"`），同时整行外容器通过三次缓出平滑平移 `translateX`：
- 当只有前导词可见时，整行略微右移使前导词处于视觉中心；
- 当核心大字到达 `secondFrame` 时，整行在 `10–11` 帧内丝滑左移回 `0px`，前导词稳稳让位、核心大字紧贴其右顺畅落定——**彻底根除 1 帧瞬跳**。

```tsx
const PUSH_EASE = Easing.out(Easing.cubic);
// offsetPx 约为后出大字宽度的一半（居中行）或后出大字全宽（右对齐行）
const rowShiftX = interpolate(frame, [secondFrame, secondFrame + 11], [initialOffsetPx, 0], {
  extrapolateLeft: "clamp",
  extrapolateRight: "clamp",
  easing: PUSH_EASE,
});
```

> 若更偏好前导词完全纹丝不动，可直接设 `initialOffsetPx = 0`（利用 `visibility: "hidden"` 锁定最终坐标），后出词设 `transformOrigin: "left center"` 防止缩放瞬撞前字。

---

## 3. `EditorialSlam` — 锐利实色重砸 + 速度驱动残影（源自 `Remocn` `WordPullback` & `TwoHit`）

**适用**：爆点情绪词、章节核心词（如「不敢。」「范式思维。」「错。」）。不用大面积模糊糊边彩光，改用 **5–6 帧收束缩放 + 速度差驱动微残影** 营造真正胶片快门冲击力：

- 缩放范围：`1.28 → 1.0`（行内紧跟前导词时设 `transformOrigin: "left center"`，并在父行使用 `display: "inline-flex"` + 合适 `gap` 防止首帧放大撞穿前一汉字）；
- 曲线：`Easing.bezier(0.14, 0.96, 0.22, 1.0)`（干脆利落，0 果冻回弹）；
- 残影：仅在瞬时速度 `vel = |scale(f) - scale(f-1)| > 0.025` 的前 2–3 帧叠一层 `scale * 1.05, opacity: 0.22` 同色残影，静止后完全消失，字面如刀切般锐利。

---

## 4. `DiagonalLightSplit` — 斜切双色光幕对比（源自 `Remocn` `VersusSplit`）

**适用**：强烈正反对比、双立场撕裂（如「低频舒适圈 vs 高能同行者」「冷灰消耗流 vs 暖金能量场」）。
**核心原理**：用动态 `clip-path: polygon(...)` 定义一条微倾对角分界线（顶偏 `+lean`，底偏 `-lean`），两侧承载不同色温光场，并在切点或转折拍触发斜向扫光边界（`edgePoly`），实现无生硬边框、极具电影张力的双极空间对比。

---

## 5. `AbsoluteRackFocus` — 零跳位焦点切换（主句退焦 + 便签前景）

**适用**：行动便签、总结金句、双层信息接力。
**关键修复**：绝不把后出现的便签塞进居中 Flex 列！上下两层分别 `position: absolute` 锚定：
- **Phase 1（便签弹出瞬间 `triggerF .. triggerF + 12`）**：主句平滑上滑退让，同时毛玻璃细金边便签卡在预设绝对坐标顺滑浮现并 4 帧靠稳；
- **Phase 2（`triggerF + 28 .. triggerF + 48`）**：若主句保留同屏，主句平滑退入浅景深虚化（`opacity: 0.34, filter: blur(2.2px)`），视线自然 100% 锁定前景便签。

---

## 6. `ClimaxOnlyCamera` — 双层高潮克制阻尼震动（源自 `claude-motion` + `Remocn` `kick`）

**核心纪律（常态稳固 × 高潮有触感）**：
- 普通小节、叙述段、轻鼓点段：**`stageTransform = "none"`、`textTransform = "none"`，文字阅读窗内 0 抖动、0 缩放泵动**；
- **第一层（重 Drop 6 帧硬冲击）**：在 `HEAVY_DROP_FRAMES`（全片重 Drop 帧；配合 `music-graphic-video` 时判定阈值见其 `references/thresholds.md` 第 4 节）触发 `kick` 冲击包络与 2 帧克制曝光瞬闪（`opacity: 0.24 → 0.10 → 0.02`）＋ 1.5× 背景视差位移：

```ts
// 0f: 1.0 -> 1f: 0.72 -> 2f: 0.42 -> 3f: 0.20 -> 4f: 0.08 -> 5f: 0.02 -> 6f+: 0
const HARD_SHAKE_DECAY = [1.0, 0.72, 0.42, 0.2, 0.08, 0.02] as const;
```

- **第二层（可选 · 高潮乐段强拍 4 帧克制微震）**：仅在高潮区间 `CLIMAX_RECOIL_RANGES` 内的小节强拍（Beat 1/3）叠加 4 帧微幅低频反馈：`[1.0, 0.52, 0.18, 0.04]`——舞台层 `±3.5 px / scale 1.010`，文字层仅 `±1.5 px / scale 1.004 / 0° 零旋转`（`freezeCheckMode: true` 时关闭）。

---

## 7. `LayeredTransition` — 实景出画叠层转场骨架（去 PPT 感）

让相邻两镜之间不再“淡成空白再出新镜”，而是在切镜起止 `8–14` 帧内同时挂载前镜实景（`prevShot`，冻结在 `prevShot.endFrame - 1` 或慢推滑出）与当前新镜：

```tsx
// 仅在转场窗口（local < transDur）挂载 prevShot 实景，过窗立即卸载，零额外渲染开销
const inTrans = prevShot && local < transDur;
const tp = interpolate(local, [0, transDur], [0, 1], {
  extrapolateLeft: "clamp",
  extrapolateRight: "clamp",
  easing: Easing.out(Easing.cubic),
});

// 按语义切换：pan_left（旧镜左推新镜右入）/ zoom_through（旧镜放大穿出）/
// diagonal_wipe（斜切擦除）/ horizon_dive（沿水平线垂直下潜）/ slit_close（光缝合拢）
```

> 原则：有情绪转折、章节切换或空间递进时用实景叠层转场；强反差重 Drop（`+3.0 LU`）仍优先干脆踩拍硬切或 4 帧冲击切，留出节奏张力。

---

## 8. `Deterministic3DCamera` — `@remotion/three` 确定性空间运镜约束

当项目确需使用 `@remotion/three` 搭建极简建筑空间（如高墙、走廊、阶梯体块）时，严禁在 `useFrame((_, delta) => ...)` 中累加相机位置或旋转角度，必须完全由 `useCurrentFrame()` 映射：

```tsx
// 正确：完全确定性，并发多线程渲染零闪帧
const frame = useCurrentFrame();
const z = interpolate(frame, [0, durationInFrames], [12, 4.5], {
  extrapolateLeft: "clamp",
  extrapolateRight: "clamp",
  easing: Easing.bezier(0.22, 1, 0.36, 1),
});
// 将 z 直接写入 <PerspectiveCamera position={[0, 1.4, z]} ... /> 或相机 ref 同步赋值
```
