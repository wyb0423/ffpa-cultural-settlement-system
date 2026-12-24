# 故土拓殖 · 发现事件配图计划

2026-12-24 · FFCS 0.5.0 · 审阅基线 `5e32103` · **待制作**

建议优先绘制 **28 张普通事件窗专图**，覆盖 20 处世界地标和 8 个受灾地区专属事件。先做其中 4 张样图，确认构图后再铺开。14 个通用事件中，另有 6 个值得换图，其余 8 个暂留原版视频。若采纳全部建议，共需 **34 张母图、34 份 DDS**。既有两枚图标继续使用。

| 批次 | 范围 | 新增母图 | 累计覆盖 | 交付条件 |
| --- | --- | ---: | ---: | --- |
| P0 试画 | 108 极地种子库、115 大苦湖、22 街巷巡测、28 试验田 | 4 | 4 | 分别用室内纵深、远岸航道、近身动作和田垄检验普通窗遮挡。 |
| P1 专属 | 其余 18 处地标、6 个灾区事件 | 24 | 28 | 每处都能从设施、物件或动作认出情节。并排看同类场景。 |
| P2 通用 | 7、9、10、11、12、13 | 6 | 34 | 优先纠正提前签约、病人代替空房、冰山代替薄霜等误读。 |
| 暂留 | 1–6、8、14 | 0 | 34 | 维持当前引用。待有对应场景需求或实机发现明显违和时复评。 |

## 现有素材能用到哪里

按[事件生成器](../../../tools/generate_discoveries.py)、[实际事件](../../../events/ffcs_discoveries.txt)和[中文正文与选项](../../../localization/simp_chinese/ffcs_discoveries_l_simp_chinese.yml)逐项核对。42 个事件共 104 个选项，全部使用普通事件窗。当前播放集的 11 个视频名均能解析到游戏本体的 `.bk2`。工程蓝图占 11 处、齿轮活塞占 9 处、蒸汽船占 5 处，合计 25 处。引用数只说明素材复用程度。判断依据为脚本、素材题材和已有窗口样图，未逐帧审片或启动游戏。

- **地标**每处全局仅发一次，既可在进度达到 50 时出现，也可在任何成功结项时补发。两条路径共用一张图。只画先遣队遇见现场人员、查看遗存的时刻。保留不同选择的可能，避免升旗、占领庆典、设备已运走或工程已复产。环境关闭、灾情已解除时画面也要成立。日内瓦和挪威北部尤其要保留日常维护的痕迹。
- **受灾地区**按四类环境各设两幕，覆盖八档特质。每对的地点、人物动作不同，值得分绘。同一事件使用一张图，兼顾适用的各个档位，靠现场防护、监测和局部损坏提示处境。环境关闭时这组事件不入池，无需洁净版。任何画面都不预演治理完成。
- **相邻包**的 `ffpa_scene_warehouse_audit` 是开箱验收，`ffpa_scene_plains_mobile_service` 是公路旁抢修，`ffpa_scene_waterworks` 是在建闸坝，`ffpa_scene_university_records` 是校方接待查档。可用来比对设备比例与构图。封存铜缆、履带修理车、旧水尺和单卷阅片机各有不同的动作对象。FFCS 的[依赖清单](../../../.metadata/metadata.json)未要求启用国家风味包或协约设定包，避免直接引用它们的贴图。
- **小图标**沿用 `ffcs_icon_homeland_settlement` 标识 42 个事件和 [20 枚地方印记](../../../common/static_modifiers/ffcs_landmarks.txt)。[7 条临时修正](../../../common/static_modifiers/ffcs_discovery_modifiers.txt)沿用它和 `ffcs_icon_settlement_corridor`。各地印记已有独立名称。事件图标按 55 px 复核，保留统一的测量杆轮廓。暂不增加逐州徽章、灾种图标、日志横幅或宽屏图。

**为什么要拆开画**　现在共用蒸汽船的五处地标中，伦敦在地下保管室清点押款，苏州在堤后翻图，马六甲在库房核对泵组，卡亚俄在货栈对账。只有大苦湖需要从引航站看见搁浅船队。若用一张新港口图整体替换，这四个室内或岸上的故事仍会丢失关键动作。

## 逐项清单

事件编号均属 `ffcs_discovery`。原画面使用生成器 `PICTURES` 中的短键。资源名为拟交付的 PNG 文件名去掉扩展名，全部对应普通窗。完成母图、裁切、接入和检查后将对应行的 □ 改为 ☑。

| 短键 | 游戏视频名（省略 `.bk2`） | 引用数 |
| --- | --- | ---: |
| `plans` | `middleeast_engineer_blueprint` | 11 |
| `gears` | `unspecific_gears_pistons` | 9 |
| `ship` | `unspecific_steam_ship` | 5 |
| `train` | `unspecific_trains` | 4 |
| `closed` | `unspecific_factory_closed` | 3 |
| `oil` | `middleeast_oil_derricks` | 3 |
| `contract` | `unspecific_signed_contract` | 2 |
| `ice` | `unspecific_iceberg` | 2 |
| `hospital` | `unspecific_sick_in_hospital` | 1 |
| `ruins` | `unspecific_devastation` | 1 |
| `mine` | `europenorthamerica_gold_prospectors` | 1 |

### 世界地标 · 20 张

| 状态 | 事件 | 原画面 | 资源名 | 构图与限制 |
| --- | --- | --- | --- | --- |
| □ P1 | `ffcs_discovery.101` 地下书库的晒图架 | `contract` | `ffcs_scene_dc_map_negative` | 华盛顿地下书库。低机位沿晒图架看向天井，师傅抽片，徒弟托起透明母版，桥墩轮廓透光可见。架边留检片灯。 |
| □ P1 | `ffcs_discovery.102` 翻过山口的水 | `plans` | `ffcs_scene_california_water_model` | 加州海岸实验室。斜俯视实体地形模型，技术员用探针沿水槽指到山口另一侧。泵和接管交代模型尺度，避免画成实景大坝。 |
| □ P1 | `ffcs_discovery.103` 休斯敦的试验台 | `oil` | `ffcs_scene_houston_valve_bench` | 休斯敦试验间。隔着防护罩侧看夹在法兰之间的阀件，检验员比对传感器引线与曲线纸。未交货的精密件仍在衬垫上。 |
| □ P1 | `ffcs_discovery.104` 泰晤士河上的押船款 | `ship` | `ffcs_scene_thames_pilot_vault` | 伦敦旧港地下室。借高窗斜光看引航员并排摊开的测深簿，沙洲轮廓逐册偏移。旁边保险格里仍有押款，二者均未装船。 |
| □ P1 | `ffcs_discovery.105` 隧道里的基准线 | `gears` | `ffcs_scene_paris_baseline` | 巴黎地下直轨。贴近轨面看测距仪与远端反射靶共线，领班在侧壁擦出旧比对痕迹。给测量班留检修步道。 |
| □ P1 | `ffcs_discovery.106` 波茨坦的冬季试验 | `train` | `ffcs_scene_potsdam_cold_test` | 波茨坦材料所。从梁端斜看钢梁架，戴手套的记录员分开同一梁端的两块吊牌。侧后方露出低温试验箱和铁路。 |
| □ P1 | `ffcs_discovery.107` 日内瓦的公共时钟 | `plans` | `ffcs_scene_geneva_time_signal` | 日内瓦地下实验设施。工程师沿机架追查一组分往各站的校时线，示波器上两道脉冲对齐。用清洁的在用仪器区别于停钟的值班室。 |
| □ P0 | `ffcs_discovery.108` 冻土下的副本 | `ice` | `ffcs_scene_arctic_seed_vault` | 挪威北部。由冷库前室向内看，厚重保温门框住密封样本架。保管员在门外翻目录，水手俯身看托盘里的大麦种袋。让人一眼看出哪批来自试种，哪批仍在库内封存。 |
| □ P1 | `ffcs_discovery.109` 莫斯科的换班表 | `train` | `ffcs_scene_moscow_switch_shift` | 莫斯科调度所旁。透过交班窗口看两班工程师共同检查台架上的道岔构件，墙上六只钟指向不同时刻。远侧轨道分岔，避免列车特写。 |
| □ P1 | `ffcs_discovery.110` 北京的水准点 | `plans` | `ffcs_scene_beijing_benchmark` | 北京调水干线桥台。贴近标石，测量员蹲着擦开铜钉旁的小冲点。扶尺同伴与远处水准仪交代复测方向，桥面仍可通行。 |
| □ P1 | `ffcs_discovery.111` 圩堤那头的起重机 | `ship` | `ffcs_scene_suzhou_levee` | 苏州圩堤内侧。水利员从传动件箱下抽出折图，顺着折线指向越过堤顶可见的吊臂。透过堤口可见水边的缆桩，吊臂对准货位。 |
| □ P1 | `ffcs_discovery.112` 东京湾的干船坞 | `gears` | `ffcs_scene_tokyo_winding_shop` | 东京湾干船坞。站在绕线机一侧看班长把漆包线样递给徒弟，铜绕组与配电柜分层，门外可辨空坞阶壁和护栏。 |
| □ P1 | `ffcs_discovery.113` 两河之间的剖面图 | `oil` | `ffcs_scene_baghdad_overlays` | 巴格达档案室。从窗外向里看两人把两张透明底图对齐在玻璃上，斜线地层与绕行渠线叠合。用套图的手势区别于华盛顿单片透光。 |
| □ P1 | `ffcs_discovery.114` 最后一轮放水 | `plans` | `ffcs_scene_punjab_tailwater` | 旁遮普分水处。越过老人卷起的袖口，看指尖把麦粒推到渠线末端。敞门内有种袋，门外一条窄渠通向远田。保留放水前的水位。 |
| □ P0 | `ffcs_discovery.115` 大苦湖的候航船队 | `ship` | `ffcs_scene_bitter_lake_anchorage` | 苏伊士运河。从引航员肩后望向湖面，窗台上摊着锚位簿，望远镜对准浅滩上倾斜的货轮。让搁浅船、浮标和连续深水航道同时可辨，打捞尚未开始。 |
| □ P1 | `ffcs_discovery.116` 加通湖的刻度 | `gears` | `ffcs_scene_gatun_spares` | 巴拿马船闸。由备件台低处望向闸门，班长收起横跨齿轮的卷尺，抬头估量门宽。画清检修平台、护栏与湖面水位痕。 |
| □ P1 | `ffcs_discovery.117` 海峡两岸的管线 | `ship` | `ffcs_scene_malacca_pump_store` | 马六甲海峡修船坞。顺库房地面黄线看两排泵组，一位库管摊开管线图，另一位从相邻货架探身纠正。视线穿过架间空位。 |
| □ P1 | `ffcs_discovery.118` 井下两千米的字迹 | `mine` | `ffcs_scene_rand_hoist_room` | 约翰内斯堡附近深矿。提升机卷筒与入井钢缆构成上部轮廓，地质员在隔离栏外展开纵向矿脉剖面，两种线色向深部接续。旁置仪器盒。 |
| □ P1 | `ffcs_discovery.119` 安格拉的海边公路 | `plans` | `ffcs_scene_angra_road_station` | 安格拉沿海公路养护站。近处桥工在停靠区车头用缺角三角尺压图，后方是沿坡弯道和维修中的桥跨。工位离开行车带。 |
| □ P1 | `ffcs_discovery.120` 卡亚俄的两本账 | `ship` | `ffcs_scene_callao_ledgers` | 卡亚俄货栈。从开箱一侧看港务员把两本账翻到对应页，矿脉图垂在箱沿，门外矿石料斗接向港区。以两册和货流方向交代山海联系。 |

### 受灾地区专属 · 8 张

| 状态 | 事件 | 原画面 | 资源名 | 构图与限制 |
| --- | --- | --- | --- | --- |
| □ P1 | `ffcs_discovery.21` 掩体的送风管 | `ruins` | `ffcs_scene_shelter_air_duct` | 核爆废墟或核尘沾染。由入口沿粗送风管看进器材间，值守者掀开一角罩布，队员在门槛处举起检测仪。服装与警戒边界一致。 |
| □ P0 | `ffcs_discovery.22` 巡测员的自行车 | `plans` | `ffcs_scene_survey_bicycle` | 核爆废墟或核尘沾染。雨后街巷的屋檐下，自行车靠墙，巡测员蹲在管井旁比对便携仪和车架上的管网图。让车轮、探头和井盖形成清楚的轮廓。 |
| □ P1 | `ffcs_discovery.23` 厂界外的值班室 | `gears` | `ffcs_scene_perimeter_watch` | 核电泄漏。隔着厂界外监测站的值班窗看技术员展开工程底图，身后是停钟、交班夹和监测台。远处围栏交代所在位置，避开堆芯内景。 |
| □ P1 | `ffcs_discovery.24` 撤离时带走的箱子 | `plans` | `ffcs_scene_evacuation_cases` | 核电泄漏。疏散点雨棚下，从推车高度看接收员揭开箱盖上层层叠贴的纸角。旁箱露出成套维修册，送件人还扶着箱把。 |
| □ P1 | `ffcs_discovery.25` 罐区的旧秤房 | `oil` | `ffcs_scene_tank_weighbridge` | 重、中度石化毒污。从秤房低矮的小窗向外看，检验员拿过磅单核对围堰内的封存罐，窗沿有两道磨痕。保留地磅与车辆进出线。 |
| □ P1 | `ffcs_discovery.26` 阀门牌背面 | `closed` | `ffcs_scene_valve_tags` | 重、中度石化毒污。老管工在有护栏的架空检修道翻转阀门牌，身后管桥分向低地两厂。手指接近铭牌，阀轮保持原位。 |
| □ P1 | `ffcs_discovery.27` 水尺上的白漆 | `plans` | `ffcs_scene_silt_gauge` | 水利溃废、灌区失修或耕地退化。平视旧水尺，守站人在安全平台给高处刻痕补白漆。沿岸泥痕退向支渠入口，保留测站设备。 |
| □ P0 | `ffcs_discovery.28` 纸袋里的试验田 | `gears` | `ffcs_scene_field_trial_bags` | 水利溃废、灌区失修或耕地退化。从农技站窗口斜看，前景一列纸袋与育苗盘，农技员指向长势不齐的小块试验田。把手势和田垄留在同一侧，避免整片丰收。 |

### 通用事件 · 建议补绘 6 张

| 状态 | 事件 | 原画面 | 资源名 | 构图与限制 |
| --- | --- | --- | --- | --- |
| □ P2 | `ffcs_discovery.7` 各户各出一人 | `contract` | `ffcs_scene_repair_yard_delegates` | 修配场门口，两名代表分别递上名单和合办出资书，接待员腾出桌面。门内可见修配工位，避免出现签约动作。 |
| □ P2 | `ffcs_discovery.9` 诊所楼上的空房 | `hospital` | `ffcs_scene_clinic_upper_floor` | 沿楼上空病房向窗边看，护士把从墙上揭下的身高表卷进行李，折床和维修器材仍靠墙。家属尚未入住。 |
| □ P2 | `ffcs_discovery.10` 沿线报平安 | `train` | `ffcs_scene_line_check` | 从门房内侧看值班员离开炉边接起有线电话，窗外一排线杆延伸出站。突出听筒、接线板和屋内距离。 |
| □ P2 | `ffcs_discovery.11` 胶片上的批注 | `plans` | `ffcs_scene_microfilm_reader` | 暗室侧面，一台阅片机投亮单卷胶片，操作员调焦，另一人抱着待查卷盒等候。让卷轴与放大光斑清楚可见。 |
| □ P2 | `ffcs_discovery.12` 岩芯缺失的那一段 | `plans` | `ffcs_scene_core_boxes` | 旧钻探站。俯看地质员把两只岩芯箱拼到一起，断开的剖面线跨过箱边接续。槽内空一段，磨损钻头放在旁边。 |
| □ P2 | `ffcs_discovery.13` 霜降前一夜 | `ice` | `ffcs_scene_valley_frost` | 薄霜清晨，近处草地两行足迹汇向一块冻硬的地，观测员俯身读探头。沿坡能找到第二处观测箱，控制霜层厚度。 |

### 通用事件 · 暂留原画面 8 项

| 状态 | 事件 | 原画面 | 处理 | 保留理由与复评方向 |
| --- | --- | --- | --- | --- |
| 暂留 | `ffcs_discovery.1` 三号库的第二道门 | `closed` | 沿用视频 | 关闭的厂门可暂交代封存。若补画，从后门看库管用锉刀分开锈住的钥匙，货架后露出铜缆卷，吊车尚未到场。 |
| 暂留 | `ffcs_discovery.2` 车队里的最后一辆 | `gears` | 沿用视频 | 机械细节能交代修配题材。若补画，从队尾打开的侧舱看履带车上的整套机具，车道留空。 |
| 暂留 | `ffcs_discovery.3` 冷库的夜班 | `gears` | 沿用视频 | 只借用机械题材。复评时优先检查是否误画仍在运转的压缩机。改画时可用手灯照亮红布标出的接头和备用变压器。 |
| 暂留 | `ffcs_discovery.4` 同炉试样 | `closed` | 沿用视频 | 停厂外景尚可。若补画，近看试验员翻转钥匙坯般的合金试片，样盒对着整批锭材。 |
| 暂留 | `ffcs_discovery.5` 留在岔线上的货车 | `train` | 沿用视频 | 铁路题材相符。若年代或行驶状态冲突，改画扳道工指向静置货车底的白线，车上仍压着成捆钢轨。 |
| 暂留 | `ffcs_discovery.6` 师傅的量规 | `gears` | 沿用视频 | 机械加工题材相近。若补画，徒弟举量规迎窗找缝，师傅在停机的车床旁观察。 |
| 暂留 | `ffcs_discovery.8` 毕业设计 | `plans` | 沿用视频 | 工程图符合改泵作业。若补画，让食堂长凳、水泵剖件和师生指认的拆轴空间同框。 |
| 暂留 | `ffcs_discovery.14` 校准日 | `gears` | 沿用视频 | 精密机械仅作占位。若补画，沿地下室长桌看匠人带秤等候，看守人抬起最大的砝码，底下露出半张旧课表。 |

## 制作与验收

采用[本包美术规格书](../specs/2026-12-06-cultural-settlement-art-spec.md)末节指定的[播放集场景规范 §2.1、§2.2、§2.4、§5.1](../../../../2050-firefall-myflavor/docs/superpowers/specs/2026-12-03-ffpa-custom-art-assets-spec.md)。叙事时点参照 [worldbuilding 11 号计划](../../../../ffpa-worldbuilding/plans/11-homeland-settlement-flavor-events-plan.md)，具体动作以本包中英文事件定稿为准。

### 画面与文件

- **画风**　2050 年代灾后仍在运作的当代社会。水粉或油画块面、轻微画布肌理。使用现场日光或工作灯，磨损集中于接触面。主区至少保留一件在用的现代物件。避免蒸汽怀旧、满画面琥珀色、夸张废墟、荧光污染与科幻设备。
- **文字与地域**　图纸靠线型、折痕和套准关系辨识，簿册用分栏、纸张厚度和装订区分。水尺可画无字刻线，阀门牌可画磨损和形状。禁用可读字、数字、伪字、现实旗徽、品牌、具名人像、真实地标复刻、宗教主体、血腥伤亡、水印或外加边框。通用事件兼顾不同地区和发起国。
- **母图**　每项交一张定稿，存放于仓外 `../ffpa-art-src/ffpa-cultural-settlement-system/scenes/<资源名>.png`。精确 2560×1440，8 位/通道、sRGB、不透明 RGB，无特殊 ICC。草稿、预览单独保存。
- **取景**　普通窗按 17∶12 等比裁切，默认从母图坐标 (260, 0) 取 2040×1440。逐图记录 `x`、`y`、`w`，宽 1700–2040，按比例求高，裁框不越界。参照[普通窗 E01、长文 E43](../../../../style-alignment/report.html#E01+E43)，右栏接近半幅且高度可变。人物面部、手势、关键物件和所指方向优先放在**裁后左半幅**，默认约为母图 x 260–1280。右侧延展场地，避免把辨识剧情的唯一线索放在文字下。
- **成品**　拟放入本包 `gfx/event_pictures/ffcs/<资源名>_event.dds`。1700×1200，DXT5（BC3），完整 mip 链。只导出 `_event`。若沿用[风味包裁切配置](../../../../2050-firefall-myflavor/tools/ffpa_art_crops.json)结构，显式设 `"wide": false`。本包目前尚无场景转换工具，接入时参照[现有转换器](../../../../2050-firefall-myflavor/tools/ffpa_png_to_dds.py)实现本包路径和校验。

### 每批交付检查

- [ ] 先看母图、DDS 和叠加普通窗遮罩的缩图，再代入中英文、两项与三项选项。P0 遮住右半幅后，108 能区分库藏与试种袋，115 能分辨浅滩与航道，22 能看清自行车旁的探头，28 能顺着手势找到试验田。
- [ ] 对话双方的脸、视线和手势互相回应，手指数目与透视正确。以同一平面的人、门和设备校验比例。通道与作业区分开，吊具下方无人，港池留出进出和转向空间。设施单独成画时无需添一排人物背影。
- [ ] 将 101／113／120 的透片、叠图、对账，108／114／28 的库藏、分水、试种，111／112／115／117 的堤岸、绕线、锚地、泵库分别并排。比较机位、轮廓和动作。只换服装、时间或色温仍会混淆时，重构画面。
- [ ] 接入时按**事件编号**在[生成器](../../../tools/generate_discoveries.py)选择 `event_image = { texture = "gfx/event_pictures/ffcs/ffcs_scene_arctic_seed_vault_event.dds" }` 等专图。未迁移项保留原 `video`。禁止全局替换共用短键。 P0 的 108 与 P2 的 13 目前共用 `ice`。重新生成事件文件，保留原有选项、触发、奖励及图标。
- [ ] 在[验证器](../../../tools/validate_mod.py)保留视频解析检查，增加专图路径、尺寸、格式、mip、逐事件绑定和反向引用检查，排除缺图、孤立 DDS 与未使用的窗口版本。按本包依赖及实际启用顺序分别核对，更新本表状态与本包规格书。
- [ ] 运行 `python3 -B tools/generate_discoveries.py` 及其 `--check`、`python3 -B tools/check_discoveries.py`、`python3 -B tools/validate_mod.py`（同时传入游戏和四个依赖的根目录）和 `git diff --check`。静态检查与实机观察分开记录。
