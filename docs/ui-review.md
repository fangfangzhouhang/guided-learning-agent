# 从选课到复现 · 界面独立评审

目标是让学生在每一屏都清楚下一步能做什么，同时保留查先修、看推导、查证据和返回原位的能力。评审对象为可运行的网页。独立审美代理只读检查截图和源码，主线程修改实现，Chrome 脚本另行验证。代理使用了 product-design:audit、Anthropic frontend-design 和 Vercel web-design-guidelines。后两项已安装到本机 Codex 技能目录，运行课程无需这些技能。

## 第一轮 · 首次打开课程

旧版在 390 像素屏幕上，目录从约 442 像素开始。推荐去第二站时，首站的再练按钮反而更醒目。子点双列使标题断行，同一视野同时出现选课、改名、进度、解释和多处相似按钮。

- 从 [Apple 布局](https://developer.apple.com/design/human-interface-guidelines/layout)和[按钮](https://developer.apple.com/design/human-interface-guidelines/buttons)提取层次原则。把课程名、进度和唯一主要操作放在上部，点击进度环进入画像。顶部仍可一键切换亮暗，低频的学生名移到头像。
- 参照 [Linear 对应用界面重设计的复盘](https://linear.app/now/how-we-redesigned-the-linear-ui)，用统一对齐的行、浅分隔线和小图标表达层级。课程目录默认只展开推荐站，进入后返回保留已打开的站。点标题进入子点，点信息图标才出现先修和待补证原因，点书签可跳到相应疑问。
- 借鉴 [ChatGPT 学习模式](https://openai.com/index/chatgpt-study-mode/)的分步互动。学生每步只面临一个小任务。先预测，再看工作点、读数、滑杆联动。桌面并排看图，手机可在电路图和负载线之间切换。详细推导和模型假设可展开。复现单独占一屏，交卷后才显示解析和波形。

以上为设计参考。页面、图标和交互电路均用原生代码绘制，没有复制外站素材。

[改前课程](screens/before-1200.png) · [改后亮色](screens/framework-1200.png) · [改后黑白灰](screens/framework-dark-1200.png)

![亮色课程页](screens/framework-1200.png)

## 第二轮 · 手机走查

|截图发现|处理和核验|
|---|---|
|长题卡元素截图出现底栏穿过按钮|保留正常固定导航。另拍真实 390 × 960 的[滚至底部整屏](screens/practice-dark-390.png)，计算按钮矩形必须完整落在上下栏之间，再点击。题卡单独截取用 1450 高度避免拼接。|
|复现后标题被顶部遮住|复现中收起队列和新增表单，答后定位到页首。校验标题和返回按钮的实际位置，返回后检查次数。|
|封面波形擦过标题|给图预留右侧独立区域并淡入，复查 [390](screens/framework-dark-390.png) 和 [320](screens/framework-dark-320.png) 像素。|
|β 与数值断开，灰阶选中不明显|短参数整组换行，选择项有对勾和 aria-pressed，另设键盘焦点环。[答题截图](screens/study-dark-390.png)可见。|

## 第三轮 · 回看修复

独立审美代理检查了两种手机宽度的五张截图，上述四项均解决。主线程随后将最窄屏子点状态放到标题下一行，使信息按钮与标题同行，并在饱和失真迁移题的答后解释里加入波形，虚线保留未削平部分。两项追加修改用脚本验证，不计入独立评审结论。

|课程与疑问|图解与应用|
|---|---|
|![手机目录](screens/framework-dark-390.png)|![手机电路图](screens/circuit-dark-390.png)|
|![疑问排期](screens/warehouse-dark-390.png)|![答后看波形](screens/doubts-dark-390.png)|

[改前图解](screens/before-sample-dark-390.png) · [亮色图解](screens/sample-390.png) · [深色图解](screens/sample-dark-390.png)

## 复核方法和范围

在已安装本机 Chrome 的环境中安装 playwright，运行 `python -m tools.smoke_browser --channel chrome --out .venv/screens`。使用临时数据库与脚本学生，不改真实学习档案。每个宽度均检查主题记忆、目录折叠、表单、图解、独测、关联题、重排、回跳和其他页面，并抽查深色对比度与横向溢出。选项位置、复现日期会随新会话和时钟变化。

证据是桌面 Chrome 的三种视口和代理视觉审阅。未做真人试学、触屏设备、读屏软件或完整无障碍标准认证。
