# 行星际借力与低推力预设计术语表

本文档记录从 e2m2e 迁出的行星际借力与低推力预设计相关术语。

## 术语

### 保真度档（Fidelity tier）
物理模型简化程度的级别，正交于数值容差档（筛选级/研究级）：档位决定“用什么
动力学模型算”，容差决定“算到多准”。Sims-Flanagan 转移工具链下辖两档，
conic 档（单中心体二体圆锥近似，封闭解快筛，用于广泛搜索）与星历档（星历
n 体数值传播，用于精化）（ADR 0050）。conic 档与星历档由
`low_thrust_preliminary` 工具链下辖（ADR 0050/0054）。
_避免_：“能力档”、“精度档”（与容差混淆）

### 段（leg）
日心多段转移的一 leg：两端由 node 界定的传播弧，conic 档或星历档二选一
（ADR 0050）。
_避免_：segment（保留给 LowThrustSegment 等既有专用用途）、分段

### 控制节点（node）
leg 交接处携带决策变量（推力/速度增量/借力参数）的点。
_避免_：结点、patch point（保留给 multiple shooting 专用）

### 节点类型（node kind）
多 leg Sims-Flanagan 链中 leg 交接节点的约束语义，二值：rendezvous（位置+
速度匹配）与 flyby（位置匹配 + Vinf 旋转：等模 |vinf in| = |vinf out| 等式约束、
转角 delta <= delta_max(r_p_min, v_eff, mu) 不等式约束，转角闭式复用 mga 的
flyby_turn_angle / flyby_pericenter_radius）。flyby 只用于中间节点，末节点
必须 rendezvous（#741）。
_避免_：“停泊点”、waypoint

### Sims-Flanagan 成本函数集（min_fuel / min_time / weighted / gtoc）
多 leg 预设计 NLP 的目标函数族（c = Isp·g_0/1000，t_ref = Sigma 名义 TOF）：
min_fuel = 平滑 L1 Sigma||Delta V_i||（equiv max 末态质量 equiv min 初始质量），
min_time = Sigma TOF/t_ref，weighted = w_dv·Sigma||Delta V_i||/c + w_t·Sigma TOF/t_ref，
gtoc = -Sigma_{交会节点含终点} exp(-p_j/c)（p_j 为节点 j 前全段 Sigma||Delta V||，
按 GTOC4 多交会定义，本仓定义性公式）。
_避免_：MALTO 目标函数（原文定义未复核，仅作人工对照出处）

### 匹配点（matchpoint）
相邻 leg 间施加的状态连续性约束及其残差组装。
_避免_：拼接点、continuity point

### 借力（gravity assist，MGA）
航天器飞越天体、借天体公转速度改变日心能量的机动：双曲线飞越中相对天体的
Vinf 大小近似守恒、方向改变，叠加天体公转速度即改变日心能量。多段借力序列
称“多借力链（MGA 链）”。
_避免_：引力弹弓、飞掠弹弓

### Tisserand 参数（日心参考）
以参考行星轨道面与半长轴 a_P 归一化的日心轨迹不变量 T = a_P/a + 2·cos i·sqrt(a(1-e^2)/a_P)，
其中 cos i 是相对该参考行星轨道面的倾角（不是相对赤道面）。圆共面理想化下恒等
T = 3 - vinf^2/v_c,P^2，无动力借力前后不变。它作借力链的筛选项与诊断量：本仓库按逐次借力
前后各报一个值供调用方自筛（不变性由飞越的 |vinf| 等模约束承担，不另设剔除条件）。
_避免_：Tisserand 常数（保留给圆限制性三体的精确不变量）、与 Jacobi 常数混称

### flyby 转角 delta
无动力双曲飞越中 Vinf 方向的偏转角，闭式 delta = 2·asin(1/(1 + r_p·vinf^2/mu))，等价于
sin(delta/2) = 1/e（双曲偏心率 e = 1 + r_p·vinf^2/mu）。r_p 越小转角越大，r_p 趋于无穷时
delta 趋于 0（零退化极限，此时近心点半径对转角无约束）。
_避免_：偏转角、转向角

### SEP 功率模型（SEP power model）
P_0（1AU 处阵列功率，W）与 P_bus（载荷常耗，W）之差为可用推进功率。SEP 档按 (1AU/r)^2 衰减，NEP 档为常数，负值截 0（ADR 0055）。
_避免_：光速推力映射（推力映射中的 c 为有效排气速度 c_e=Isp·g_0，非真空光速）

### Edelbaum Delta V（Edelbaum delta-V）
低推力多圈螺旋的解析 Delta V 近似，共面圆-圆为 |v_1-v_2|，含倾角项为 sqrt(v_1^2+v_2^2-2v_1v_2cos(pi Delta i/2))（Edelbaum 1961，ADR 0055 ①/⑤ 类 oracle）。
_避免_：冲量余弦定理形式（无 pi/2 因子，低估低推力含面变代价）

### 螺旋初猜（spiral guess）
MALTO spiral-guess 同款常推力弧初猜，方向 parallel ±v_hat（抬升 +v_hat、降低 -v_hat），作为低推力转移求解的初值（ADR 0055，#724）。
_避免_：与配点/打靶求解器内点初猜混淆
