// 文件用途：轻量弹簧动画工具（apple-design 手感层，skill §3/§4/§5/§6/§9/§14）
// - 参数用 Apple 的设计语言：阻尼比 ζ（1=临界阻尼不回弹，~0.8=带惯性时轻微回弹）
//   + response（到达目标的快慢，秒；不是固定时长，落位时间由参数自然产生）
// - rAF 驱动、半隐式欧拉积分（子步进保证大帧间隔下稳定）
// - 可打断：动画中途可随时 stop 在当前画面值，或 retarget 换目标且保留当前速度，
//   不出现速度断崖（skill §3）
// - prefers-reduced-motion 时直达终值（skill §14）
// 不引入任何新依赖。

// 是否开启了系统级「减弱动效」
export function prefersReducedMotion() {
  return typeof window !== 'undefined'
    && window.matchMedia
    && window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

// 单值弹簧：x 当前值、v 当前速度、target 目标值
export class Spring {
  constructor(x = 0) {
    this.x = x
    this.v = 0
    this.target = x
    this.zeta = 1
    this.response = 0.4
    this.raf = null
    this.lastT = 0
    this.onUpdate = null // (x) => void，每帧回调
    this.onRest = null // 落位回调
  }

  // 设置阻尼比与 response，链式调用
  set(zeta, response) {
    this.zeta = zeta
    this.response = response
    return this
  }

  // 动画到目标值；velocity 为交接的初速度（skill §5），不传则保留当前速度
  to(target, velocity) {
    this.target = target
    if (velocity !== undefined) this.v = velocity
    if (prefersReducedMotion()) {
      this.stop()
      this.x = target
      this.v = 0
      this.onUpdate && this.onUpdate(this.x)
      this.onRest && this.onRest()
      return this
    }
    if (!this.raf) {
      this.lastT = performance.now()
      const step = (now) => {
        // 帧间隔钳制，避免切后台回来一帧跳变；子步进积分保稳定
        let dt = Math.min((now - this.lastT) / 1000, 0.05)
        this.lastT = now
        const w = (2 * Math.PI) / this.response
        const k = w * w
        const c = 2 * this.zeta * w
        const sub = Math.max(1, Math.ceil(dt / (1 / 240)))
        const h = dt / sub
        for (let i = 0; i < sub; i++) {
          const a = -k * (this.x - this.target) - c * this.v
          this.v += a * h
          this.x += this.v * h
        }
        this.onUpdate && this.onUpdate(this.x)
        // 落位判定：足够接近且速度足够小则吸附终值停表
        if (Math.abs(this.x - this.target) < 0.05 && Math.abs(this.v) < 0.5) {
          this.x = this.target
          this.v = 0
          this.raf = null
          this.onUpdate && this.onUpdate(this.x)
          this.onRest && this.onRest()
          return
        }
        this.raf = requestAnimationFrame(step)
      }
      this.raf = requestAnimationFrame(step)
    }
    return this
  }

  // 立即停在当前画面值（被手抓住时用，skill §3：从 presentation 值接续）
  stop() {
    if (this.raf) cancelAnimationFrame(this.raf)
    this.raf = null
    this.v = 0
    return this
  }

  get running() {
    return this.raf !== null
  }
}

// 惯性投影（skill §6）：按释放速度推算手势「想去」的落点，
// decelerationRate 0.998 为正常滚动手感
export function project(velocity, decelerationRate = 0.998) {
  return (velocity / 1000) * decelerationRate / (1 - decelerationRate)
}

// 橡皮筋阻力（skill §9）：越过边界后跟随量渐进衰减，而非硬停
export function rubberband(overshoot, dimension, constant = 0.55) {
  return (overshoot * dimension * constant) / (dimension + constant * Math.abs(overshoot))
}
