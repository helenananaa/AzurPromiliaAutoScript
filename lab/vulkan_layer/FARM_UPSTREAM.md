# 家园挂机项目源码核查与适配实验

2026-12-20 · 仅评估家园入口、农田、耕作小屋和种子仓库。下文链接固定到核查的提交。没有启动第三方游戏插件，也没有执行投种、购买或领取。

**建议保留 APAS 的家园操作和结果核对，把 APC 的种子规划接成可选模块。** 在核查的项目中，没有发现能像成熟的 ALAS 任务一样，仅替换识别和输入就能证明整轮收播成功的上游。最接近内部状态观察的是 Cabbird，最容易独立复用的是 APC 的规划函数。两个结论的依据不同。

## APC v0.3.93 的实际调用链

- [页面图](https://github.com/X-Zero-L/AzurPromiliaCopilot/blob/2eed3b21cf7c220c8ed2e5586cc5c573021c68c4/tasks/base/page.py#L269-L287)有主菜单到家园中枢、耕作小屋、种子仓库的直接路径。[Home.run](https://github.com/X-Zero-L/AzurPromiliaCopilot/blob/2b35dbd97ad7dbf6ed0e414bca22b062823317db/tasks/home/home.py#L50-L111)还串联其他模块，种田前可能先跑扩建等步骤。只取农田功能时用不到整条日常链。
- [farm 和 farm_plant](https://github.com/X-Zero-L/AzurPromiliaCopilot/blob/2b35dbd97ad7dbf6ed0e414bca22b062823317db/tasks/home/farm.py#L598-L675)会从小屋收获、打开仓库、读取队列和库存、规划并存入。从已打开数量卡的仓库开始会跳过收获。普通分支只读可见库存，攻略分支才尝试翻页。[地块数](https://github.com/X-Zero-L/AzurPromiliaCopilot/blob/2b35dbd97ad7dbf6ed0e414bca22b062823317db/tasks/home/farm.py#L528-L537)取等级允许数量减未开垦数，无等级时返回零。[队列读取](https://github.com/X-Zero-L/AzurPromiliaCopilot/blob/2b35dbd97ad7dbf6ed0e414bca22b062823317db/tasks/home/farm.py#L386-L441)按图标反推最低品阶。APAS 可以直接提供有物品号和数量的有序队列。
- [plan_seeds](https://github.com/X-Zero-L/AzurPromiliaCopilot/blob/2b35dbd97ad7dbf6ed0e414bca22b062823317db/tasks/home/farm.py#L156-L216)能从库存、已排队种子、需求、预留量和地块小时预算生成建议。需求先于填充，还会跨品阶抵扣。它没有地块当前作物、剩余时间、奇波工作状态或小屋待领批次参数。[配置默认值](https://github.com/X-Zero-L/AzurPromiliaCopilot/blob/2b35dbd97ad7dbf6ed0e414bca22b062823317db/module/config/home/home.args.yaml#L1-L29)包含自动买种。不要把购物、出售或高星种子使用偏好一起继承。
- [收获判断](https://github.com/X-Zero-L/AzurPromiliaCopilot/blob/2b35dbd97ad7dbf6ed0e414bca22b062823317db/tasks/home/farm.py#L287-L319)会等待奖励界面，但短时间看不到按钮也会判空。[数量输入与存入](https://github.com/X-Zero-L/AzurPromiliaCopilot/blob/2b35dbd97ad7dbf6ed0e414bca22b062823317db/tasks/home/farm.py#L443-L470)在数量输入通过后退出存入按钮循环便返回请求数量。[调用方](https://github.com/X-Zero-L/AzurPromiliaCopilot/blob/2b35dbd97ad7dbf6ed0e414bca22b062823317db/tasks/home/farm.py#L647-L659)累加这个值。[页面截图用例](https://github.com/X-Zero-L/AzurPromiliaCopilot/blob/2eed3b21cf7c220c8ed2e5586cc5c573021c68c4/tests/home/test_home.py#L116-L139)和[仓库识别用例](https://github.com/X-Zero-L/AzurPromiliaCopilot/blob/2b35dbd97ad7dbf6ed0e414bca22b062823317db/tests/home/test_farm.py#L81-L98)只说明单帧识别有覆盖。没有据此认定无人值守可靠，也没有把已关闭的 [#54](https://github.com/X-Zero-L/AzurPromiliaCopilot/issues/54) 当作当前版本仍有故障的证据。
- 交叉核对发布版 2b35dbd 与默认分支 2eed3b2。家园入口、种田模块、配置、种子与售价表、农田测试 6 个文件内容相同。

## 离线验证

1. [回放工具](apc_replay.py)验证 4 份 APC 文件的 SHA-256。种子和售价表仅解析字面量，用轻量注册表提供查询。运行固定行段中的原版规划函数及 [TestPlan](https://github.com/X-Zero-L/AzurPromiliaCopilot/blob/2b35dbd97ad7dbf6ed0e414bca22b062823317db/tests/home/test_farm.py#L20-L78)，7 个用例全部通过。未启动 APC、Alasio、OCR 或设备驱动。该结果仅覆盖规划。
2. 用真实生长中、领取后快照分别输入相同的假设可用地数。物品号、配置号、品阶、作物、尺寸和适用田地逐项核对。[因子果树](https://github.com/X-Zero-L/AzurPromiliaCopilot/blob/2b35dbd97ad7dbf6ed0e414bca22b062823317db/tasks/home/keywords/seed.py#L786-L805)等树种的物品号为零，只能按配置识别并排除。[水灵瓜](https://github.com/X-Zero-L/AzurPromiliaCopilot/blob/2b35dbd97ad7dbf6ed0e414bca22b062823317db/tasks/home/keywords/seed.py#L1206-L1225)也说明不能对物品号简单减常数来推配置号。
3. 两份快照在同样的预算参数下得到相同计划。现有作物只要没改变库存和队列，规划器感知不到新占用的田地。[普通金麦](https://github.com/X-Zero-L/AzurPromiliaCopilot/blob/2b35dbd97ad7dbf6ed0e414bca22b062823317db/tasks/home/keywords/seed.py#L8-L27)基础时间 900 秒、产量 4，单次实测浇水后倒计时 660 秒、产量 5。可能存在加成，样本不足以归因或改写全局常数。用运行时完成时间安排复查，用待领变更确认实际产量。
4. 单独模拟 [seed_type_quantity](https://github.com/X-Zero-L/AzurPromiliaCopilot/blob/2b35dbd97ad7dbf6ed0e414bca22b062823317db/tasks/home/farm.py#L443-L470) 的 UI 依赖，令数量输入成功、请求数量为 1。存入按钮首帧缺失、看见但未点中后消失、已点后消失三种情况下均返回 1。第一种点击函数调用次数为零。这证明返回值不足以作为库存变更凭据，未统计实机发生率。

复现规划实验需要本地 APC v0.3.93 源码和单份 farm JSON，命令中的地数只是情景假设。工具不会下载依赖、连接设备或执行计划。

```powershell
python -B -m lab.vulkan_layer.apc_replay $apcSource $farmJson --plots 1 --hours 4 --reserve 10
python -B -m unittest lab.vulkan_layer.test_apc_replay
```

## 其他上游的代码证据

| 项目 | 查到的实际行为 | 对 APAS 的价值 |
| --- | --- | --- |
| Cabbird v1.6.0 | [更新入口](https://github.com/CabbirdAP/Cabbird/blob/559aa1b606381510fb5156039ec2e3ed015808c6/plugins/HomeAutomation/plugin.cpp#L175-L196)按约 400 ms 间隔触发工作。[农田循环](https://github.com/CabbirdAP/Cabbird/blob/559aa1b606381510fb5156039ec2e3ed015808c6/plugins/HomeAutomation/home_native.hpp#L186-L227)逐地检查成熟、需水和空地，有动作上限与冷却。[开发分支](https://github.com/CabbirdAP/Cabbird/blob/8c29393bc0102eb94c53b14b99ed545f9e6e82bd/plugins/HomeAutomation/home_native.hpp#L259-L320)增加了分批收割。 | 最接近我们的状态来源。它直接对单地块操作，不能假定其请求已完成，也不能与小屋奇波并行调度同一地块。借鉴状态分类、节流和上限。 |
| Cabbird-HomeAutomation 独立分支 | [保留原作物、指定种子、库存最多](https://github.com/wuyaomin248-stack/Cabbird-HomeAutomation/blob/b6b505053f30acd9293428045c11e4ccf4c102d2/HomeAutomation/home_native.hpp#L31-L47)有实际策略。[执行分支](https://github.com/wuyaomin248-stack/Cabbird-HomeAutomation/blob/b6b505053f30acd9293428045c11e4ccf4c102d2/HomeAutomation/home_native.hpp#L205-L222)先扣本地候选数，作者在[已知问题](https://github.com/wuyaomin248-stack/Cabbird-HomeAutomation/blob/b6b505053f30acd9293428045c11e4ccf4c102d2/docs/%E5%B7%B2%E7%9F%A5%E9%97%AE%E9%A2%98.md#L7-L10)明确说明尚未核对实际消耗和成长。 | 可参考选种偏好。不能据此声称有实机闭环。 |
| azur-promilia-merchant v1.0.6 | [日常入口](https://github.com/Ling-LA/azur-promilia-merchant/blob/711389fec1f8ef7a655c162acdfc09c80053e36b/merchant/home.py#L104-L124)可选补种。[补种过程](https://github.com/Ling-LA/azur-promilia-merchant/blob/711389fec1f8ef7a655c162acdfc09c80053e36b/merchant/farm_seeds.py#L355-L440)跨页比较品阶，目标槽变化或同种图标新增后再读一帧，确认失败暂停，单轮最多 24 组。[测试](https://github.com/Ling-LA/azur-promilia-merchant/blob/711389fec1f8ef7a655c162acdfc09c80053e36b/tests/test_farm_seeds.py#L78-L148)覆盖了拖动和队列压缩。 | 仓库核对最值得借鉴，结果仍止于入仓。我们用物品数量差和田地变化替代图标。 |
| ok-ap v0.11.5 | [家园日常](https://github.com/longer-sausage/ok-ap/blob/87af42332c0f7588018e1e709c3ce6e8e52d59f8/src/tasks/onetime/home_daily_task.py#L58-L116)先领取和孵化，按配置购买与一键添加。[领取逻辑](https://github.com/longer-sausage/ok-ap/blob/87af42332c0f7588018e1e709c3ce6e8e52d59f8/src/home/harvest.py#L48-L87)跟踪待确认目标，超时也可能移入完成集合。[重试测试](https://github.com/longer-sausage/ok-ap/blob/87af42332c0f7588018e1e709c3ce6e8e52d59f8/tests/test_home_daily_task.py#L261-L312)覆盖仓库界面。 | 单项任务有实现，无法按物品号和颗数对账。[生产订单规划](https://github.com/longer-sausage/ok-ap/blob/87af42332c0f7588018e1e709c3ce6e8e52d59f8/src/home/planner.py#L235-L339)可另作生产研究。 |
| AzurAssistant | [调用入口](https://github.com/1848639272/AzurAssistant/blob/4fbd3b1389bb88330f21a251301620d873d7937e/AzurAssistant/Features/HomeCenter/HomeCenterTask.cs#L255-L269)进入[种子仓库](https://github.com/1848639272/AzurAssistant/blob/4fbd3b1389bb88330f21a251301620d873d7937e/AzurAssistant/Features/HomeCenter/HomeFarmWorkflow.cs#L48-L105)，最多点两次，比较格子像素变化，没变化按仓满处理。 | 不能区分满仓、无可用种子和输入未生效。 |
| MaaAP / BsoGI | [MaaAP](https://github.com/YeElysia/MaaAP/blob/95d355c80a9755885083a2e32446f6df85fb3445/maa_ap/tasks/home.py#L339-L395)按优先级匹配图标并在点击后累计，[BsoGI](https://github.com/CRACYHUANHU/BsoGI/blob/457b003d00e776f8455091906a98e5d53b23cf9b/bso_gi/tasks/builtin/home_base.py#L411-L454)会比较前后槽位，未变化但已有种子也可通过。 | 可参考配置项和队列上限。未把八格上限视作游戏硬规则。 |
| blue-star-daily | [任务分发](https://github.com/jiaxinjiang15/blue-star-daily/blob/67f92873f3fad399fccc669f1caa8dd19e2b6ead/Android/app/src/main/python/blue_star_auto.py#L2589-L2603)可走到[种子重排](https://github.com/jiaxinjiang15/blue-star-daily/blob/67f92873f3fad399fccc669f1caa8dd19e2b6ead/Android/app/src/main/python/blue_star_auto.py#L1689-L1738)，存在清空现有队列及补购逻辑。 | 不符合保留用户队列和默认零购买的目标。 |
| AzurHomePlanner / azur-hearth-watch / moca | [收益估算](https://github.com/YuChenLiao/AzurHomePlanner/blob/c6e2e476acea25720e3cd4c53f9a122f04840a35/src-tauri/src/planner.rs#L383-L486)考虑时长、产量加成。[验收记录](https://github.com/huoshaoyun0310146/azur-hearth-watch/blob/303ef57ca4dd637caa0782e2aa4bb9a283865ec5/docs/%E9%AA%8C%E6%94%B6%E6%8A%A5%E5%91%8A.md#L53-L70)区分沙盘和实机只读。[moca 家园入口](https://github.com/limitcool/moca/blob/968393a0120e6fa54292cba7207071403a2b87e2/games/azur-promilia/resource/pipeline/homeland.json#L1-L8)只有空动作。 | 估算、沙盘或入口各有用途，均不作为完整挂机证据。 |

本次仅对 APC 做了函数级离线执行。其他项目按固定提交核查代码或上游验收记录。APC 和 AzurAssistant 有 GPLv3 文本，Cabbird、ok-ap、MaaAP 是 AGPLv3，未在 merchant 核查到明确的项目级授权。当前本地工具不包含第三方源码，其他项目只作行为比较。

## 第一阶段的适配边界

1. 主菜单 → 家园中枢 → 耕作小屋 → 种子管理。先限定在可交叉核对地块的家园内。村里缓存可读，持续更新和跨场景操作均未验证。不需要大世界路线控制。
2. 优先处理已有待领物，UI 仍显示空箱时只重开一次。领取以同批次消失、经验清零和奖励页为证。已有任务在途时不挂第二个控制器。
3. 规划只给候选。扣除已占田地、在途种子、用户预留和不可用工位。限定种子白名单和本轮最大数量，无匹配则暂停。每次只发一次存入，区分背包扣减、排队、播下、奇波收割与领取。
4. 以后续真实快照重新决定下一步。应覆盖队列被迅速消费、合并堆叠、工位空缺、断线和重启。只有连续多轮通过后才适合无人值守。
