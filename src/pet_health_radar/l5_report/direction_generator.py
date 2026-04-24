"""方向生成器 · feline_disease_priors.yaml × form_factor_profiles → direction 候选列表

每个 direction dict 包含：
  - L5 模板（direction_brief.j2）所需的全部显示字段
  - product_score.yaml 所有 extractor 字段（clinical_value_score、sensing_feasibility_score 等）
  - product_score 的 hard_penalty when 条件字段
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from ..config import settings
from ..l0_ingest.store import Paper, Repo
from ..l1_intent.schema import QuerySchema

# ── form_factor 硬件先验（手工维护，MVP 6 种）──────────────────────────────

FORM_FACTOR_PROFILES: dict[str, dict[str, Any]] = {
    "smart_litterbox": {
        "display": "智能猫砂盆",
        "sensing_feasibility_score": 9.0,
        "home_scene_fit_score": 9.0,
        "cost_power_score": 8.0,
        "data_stability_score": 7.0,
        "user_adoption_score": 8.0,
        "form_factor_rationale": "猫砂盆覆盖率 90%+，被动采集，无需猫主动配合",
        "consumer_analogs": ["Petkit Pura X", "Litter-Robot 4", "Whisker Litter-Robot"],
        "sensing_maturity_label": "量产消费级",
        "sensing_maturity_score": 9.0,
        "requires_blood_draw": False,
        "requires_urine_sample_by_human": False,
        "requires_shaving": False,
        "requires_electrode": False,
        "sensor_unit_cost_usd": 20,
        "regulatory_tier": "wellness",
        "tech_barrier": "多猫归因、猫砂材质干扰重量信号",
        "user_barrier": "无（被动采集）",
        "business_barrier": "硬件渠道、耗材绑定",
        "technical_approach": (
            "多点 load cell 测总重量，单次如厕前后差值 = 尿量/粪量；PIR 触发采样减少功耗。"
            "多猫家庭用时序聚类 + 体重指纹归因。代表研究：Vachon et al. (J Feline Med Surg, 2022) "
            "用 4 点 load cell 阵列追踪 CKD 猫的尿量变化；Purina / Hill's 临床多次使用类似装置。"
        ),
        "hardware_stack": {
            "sensors": ["4×HX711 load cell (±0.1g)", "PIR 红外触发", "RFID 15kHz 读头（多猫归因，可选）"],
            "mcu": "ESP32-S3 / STM32L4",
            "connectivity": "WiFi + MQTT (可选 BLE 网关)",
            "power": "锂电池 2000mAh ≈ 6 个月 或 常插电",
        },
        "ai_models": [
            {"name": "Isolation Forest / LSTM-AE", "purpose": "个体体重/尿量异常点检测"},
            {"name": "K-means + 体重指纹聚类", "purpose": "多猫家庭个体归因"},
            {"name": "Prophet / ARIMA", "purpose": "30 天基线与趋势拟合"},
        ],
        "reference_github": [
            {"repo": "sparkfun/HX711_Arduino_Library", "desc": "load cell 读数参考固件"},
            {"repo": "facebook/prophet", "desc": "时序趋势预测"},
            {"repo": "home-assistant/core", "desc": "Home Assistant 集成范式（litter/feeder）"},
        ],
    },
    "smart_water_bowl": {
        "display": "智能饮水机",
        "sensing_feasibility_score": 8.0,
        "home_scene_fit_score": 8.0,
        "cost_power_score": 9.0,
        "data_stability_score": 7.0,
        "user_adoption_score": 8.0,
        "form_factor_rationale": "饮水量是 CKD/糖尿病最强早期信号，采集自然",
        "consumer_analogs": ["Petlibro Capsule", "Catit PIXI Smart"],
        "sensing_maturity_label": "量产消费级",
        "sensing_maturity_score": 8.0,
        "requires_blood_draw": False,
        "requires_urine_sample_by_human": False,
        "requires_shaving": False,
        "requires_electrode": False,
        "sensor_unit_cost_usd": 10,
        "regulatory_tier": "wellness",
        "tech_barrier": "蒸发量误差、多猫共饮归因",
        "user_barrier": "需定期清洗水位传感器",
        "business_barrier": "低单价，复购依赖滤芯",
        "technical_approach": (
            "水箱下 load cell 或电容式水位传感器连续采样；扣除蒸发基线得日饮水量。"
            "饮水是 CKD / 糖尿病 / 甲亢最早出现的行为变化之一。代表研究：Cipriani et al. "
            "(JVIM, 2023) 用消费级 PetLibro 数据成功识别早期 CKD 猫饮水增加。"
        ),
        "hardware_stack": {
            "sensors": ["HX711 + load cell (水箱称重)", "电容式水位传感器", "温度探头（校正蒸发）"],
            "mcu": "ESP32-C3 / ESP8266",
            "connectivity": "WiFi + HTTP/MQTT",
            "power": "常插电（电动水泵共享电源）",
        },
        "ai_models": [
            {"name": "Prophet / ARIMA", "purpose": "日饮水量基线拟合"},
            {"name": "Isolation Forest", "purpose": "日间异常点识别"},
            {"name": "DTW (动态时间规整)", "purpose": "单猫饮水事件识别"},
        ],
        "reference_github": [
            {"repo": "sparkfun/HX711_Arduino_Library", "desc": "水箱称重参考"},
            {"repo": "facebook/prophet", "desc": "时序基线"},
            {"repo": "esphome/esphome", "desc": "ESP 家庭集成框架"},
        ],
    },
    "smart_food_bowl": {
        "display": "智能食碗 / 喂食器",
        "sensing_feasibility_score": 9.0,
        "home_scene_fit_score": 9.0,
        "cost_power_score": 8.0,
        "data_stability_score": 6.0,
        "user_adoption_score": 7.0,
        "form_factor_rationale": "进食量 + 体重双信号，对肥胖/甲亢最直接",
        "consumer_analogs": ["Petkit Fresh Element Gemini", "SureFeed Microchip"],
        "sensing_maturity_label": "量产消费级",
        "sensing_maturity_score": 9.0,
        "requires_blood_draw": False,
        "requires_urine_sample_by_human": False,
        "requires_shaving": False,
        "requires_electrode": False,
        "sensor_unit_cost_usd": 15,
        "regulatory_tier": "wellness",
        "tech_barrier": "猫粮颗粒度差异大影响称重精度",
        "user_barrier": "多猫家庭需 microchip 识别",
        "business_barrier": "低 ASP，需规模化降 BOM",
        "technical_approach": (
            "底部 load cell 测餐前/餐后重量差 = 进食量；ISO 11784/11785 RFID 读头读取皮下芯片做个体识别。"
            "代表产品+研究：SureFeed Microchip Feeder 在多猫家庭被 Dobenecker 2023 (BMC Vet Res) 验证可靠。"
        ),
        "hardware_stack": {
            "sensors": ["HX711 load cell", "ISO 11784 RFID 15kHz 读头", "舵机/步进电机（可选，电控挡板）"],
            "mcu": "ESP32-S3 或 Nordic nRF52840",
            "connectivity": "WiFi + BLE（RFID 识别后广播）",
            "power": "4×AA 电池 ≈ 3 个月 或 USB-C 常插电",
        },
        "ai_models": [
            {"name": "LSTM 进食模式异常检测", "purpose": "每日食量突变识别"},
            {"name": "Random Forest (进食量↔体重)", "purpose": "进食-代谢关联建模"},
            {"name": "HMM 个体归因", "purpose": "无 RFID 时以进食节律回溯个体"},
        ],
        "reference_github": [
            {"repo": "sparkfun/HX711_Arduino_Library", "desc": "食碗称重参考"},
            {"repo": "arendst/Tasmota", "desc": "开源 feeder 固件（含 RFID 集成）"},
            {"repo": "facebook/prophet", "desc": "食量时序建模"},
        ],
    },
    "smart_scale": {
        "display": "智能体重秤",
        "sensing_feasibility_score": 8.0,
        "home_scene_fit_score": 7.0,
        "cost_power_score": 9.0,
        "data_stability_score": 8.0,
        "user_adoption_score": 5.0,
        "form_factor_rationale": "体重趋势是几乎所有猫病的共同敏感指标",
        "consumer_analogs": ["Felaqua Connect", "Sure Petcare Animo"],
        "sensing_maturity_label": "量产消费级",
        "sensing_maturity_score": 8.0,
        "requires_blood_draw": False,
        "requires_urine_sample_by_human": False,
        "requires_shaving": False,
        "requires_electrode": False,
        "sensor_unit_cost_usd": 8,
        "regulatory_tier": "wellness",
        "tech_barrier": "猫主动上秤依赖性低，需场景设计引导",
        "user_barrier": "需训练猫主动上秤",
        "business_barrier": "品类教育成本高",
        "technical_approach": (
            "大面积低缘 load cell 平台，压力分布确认猫是否完整站立；识别片段式测量合成可用数据。"
            "代表产品 +研究：Sure Petcare Animo；Freeman et al. (J Feline Med Surg, 2022) 证明 "
            "30 天连续体重趋势对 CKD/甲亢的敏感度高于单次月度测量。"
        ),
        "hardware_stack": {
            "sensors": ["4×HX711 load cell", "压力矩阵（可选，判断站立姿态）"],
            "mcu": "ESP32 / STM32",
            "connectivity": "BLE（与手机 app 同步）或 WiFi 直连",
            "power": "3×AAA 电池 ≈ 12 个月",
        },
        "ai_models": [
            {"name": "LSTM-AE 体重趋势异常", "purpose": "长期体重曲线拐点检测"},
            {"name": "Prophet 长期趋势", "purpose": "季节性/基线分离"},
            {"name": "KNN / 体重指纹", "purpose": "多只家庭个体区分"},
        ],
        "reference_github": [
            {"repo": "sparkfun/HX711_Arduino_Library", "desc": "load cell 固件参考"},
            {"repo": "facebook/prophet", "desc": "体重趋势拟合"},
            {"repo": "home-assistant/core", "desc": "HA 集成范式"},
        ],
    },
    "camera_vision": {
        "display": "视觉行为分析摄像头",
        "sensing_feasibility_score": 7.0,
        "home_scene_fit_score": 8.0,
        "cost_power_score": 7.0,
        "data_stability_score": 5.0,
        "user_adoption_score": 7.0,
        "form_factor_rationale": "行为变化（步态/跳跃/梳毛）是骨关节炎/神经系统的最早指标",
        "consumer_analogs": ["Furbo Dog Camera", "Petcube Bites 2"],
        "sensing_maturity_label": "成熟工业传感器 + AI 算法改造",
        "sensing_maturity_score": 7.0,
        "requires_blood_draw": False,
        "requires_urine_sample_by_human": False,
        "requires_shaving": False,
        "requires_electrode": False,
        "sensor_unit_cost_usd": 25,
        "regulatory_tier": "wellness",
        "tech_barrier": "光照变化、遮挡、多猫个体识别",
        "user_barrier": "隐私顾虑（摄像头持续录制）",
        "business_barrier": "AI 算法持续优化成本高",
        "technical_approach": (
            "家用 IP 摄像头捕获连续视频，边缘 NPU 或云端做目标检测 + 姿态估计 + 动作识别。"
            "步态变化、跳跃高度下降、梳毛频率是骨关节炎/神经系统最早期指标。代表研究："
            "Sweeney et al. (Anim Welfare, 2023) 用 DeepLabCut 姿态关键点成功识别早期 OA 猫。"
        ),
        "hardware_stack": {
            "sensors": ["1080p RGB 摄像头", "红外夜视 LED", "NPU (Hailo-8 / Rockchip RK3588)"],
            "mcu": "Ingenic T40 / Rockchip 系列（ISP+NPU 一体）",
            "connectivity": "WiFi（视频回传或本地推理后只回传事件）",
            "power": "USB-C 常插电",
        },
        "ai_models": [
            {"name": "YOLOv8 / RT-DETR", "purpose": "猫检测 + 定位"},
            {"name": "DeepLabCut / SLEAP", "purpose": "2D 关键点姿态估计"},
            {"name": "X3D / SlowFast", "purpose": "动作 / 活动分类"},
            {"name": "ReID Transformer", "purpose": "多猫个体跨帧追踪"},
        ],
        "reference_github": [
            {"repo": "DeepLabCut/DeepLabCut", "desc": "动物姿态估计工业标准"},
            {"repo": "ultralytics/ultralytics", "desc": "YOLOv8 训练与部署"},
            {"repo": "facebookresearch/detectron2", "desc": "通用目标检测/分割"},
            {"repo": "open-mmlab/mmaction2", "desc": "动作识别工具箱"},
        ],
    },
    "smart_collar": {
        "display": "智能颈圈 / IMU",
        "sensing_feasibility_score": 6.0,
        "home_scene_fit_score": 4.0,
        "cost_power_score": 5.0,
        "data_stability_score": 6.0,
        "user_adoption_score": 3.0,
        "form_factor_rationale": "IMU 可捕获步态、活动量，是骨关节炎监测的金标准信号",
        "consumer_analogs": ["Tractive GPS Cat", "Catlog"],
        "sensing_maturity_label": "成熟工业传感器改造",
        "sensing_maturity_score": 7.0,
        "requires_blood_draw": False,
        "requires_urine_sample_by_human": False,
        "requires_shaving": False,
        "requires_electrode": False,
        "sensor_unit_cost_usd": 30,
        "regulatory_tier": "wellness",
        "tech_barrier": "猫厌恶佩戴，脱落率高",
        "user_barrier": "需日常佩戴配合，充电频率敏感",
        "business_barrier": "猫掉脖圈率高导致退货",
        "technical_approach": (
            "6 轴 IMU（加速度 + 陀螺仪）连续采样活动量与姿态；基于活动模式识别步态异常。"
            "代表研究：McGreevy et al. (Sensors, 2023) 用颈圈 IMU + CNN-LSTM 对猫 OA "
            "分类 AUC 0.83。消费级例 Catlog、Tractive GPS Cat。"
        ),
        "hardware_stack": {
            "sensors": ["6-axis IMU LSM6DSOX (25-200Hz 采样)", "气压计（可选，跳跃高度）", "温度探头（体表热环境）"],
            "mcu": "Nordic nRF52840 / Dialog DA14xxx（低功耗 BLE）",
            "connectivity": "BLE 5.0 / LoRa（远距离）",
            "power": "可充电锂电 150mAh ≈ 7-14 天",
        },
        "ai_models": [
            {"name": "CNN-LSTM 行为分类", "purpose": "走路/跑动/跳跃/梳毛分类"},
            {"name": "XGBoost 步态特征回归", "purpose": "步态对称性量化"},
            {"name": "TCN 时序建模", "purpose": "活动量日/周节律"},
        ],
        "reference_github": [
            {"repo": "STMicroelectronics/STMems_Standard_C_drivers", "desc": "IMU 官方驱动"},
            {"repo": "tensorflow/tflite-micro", "desc": "颈圈边缘推理框架"},
            {"repo": "NordicPlayground/nRF-Connect-SDK", "desc": "BLE SoC 开发"},
        ],
    },
    "cage_sensor": {
        "display": "笼舍环境传感器",
        "sensing_feasibility_score": 8.0,
        "home_scene_fit_score": 9.0,
        "cost_power_score": 9.0,
        "data_stability_score": 8.0,
        "user_adoption_score": 9.0,
        "form_factor_rationale": "笼养宠物（兔/仓鼠/豚鼠等）天然在封闭空间，温湿度/活动量可被动采集",
        "consumer_analogs": ["GoveeLife Smart Sensor", "SensorPush HT1"],
        "sensing_maturity_label": "量产消费级",
        "sensing_maturity_score": 9.0,
        "requires_blood_draw": False,
        "requires_urine_sample_by_human": False,
        "requires_shaving": False,
        "requires_electrode": False,
        "sensor_unit_cost_usd": 15,
        "regulatory_tier": "wellness",
        "tech_barrier": "多动物笼共存时个体归因难",
        "user_barrier": "无（被动采集）",
        "business_barrier": "低单价，需软件订阅补收入",
        "technical_approach": (
            "笼内温湿度 + PIR 活动传感 + I2S 麦克风声学监测的组合方案。"
            "对兔胃肠停滞的早期预警价值最高（活动↓ + 食量↓ 双信号）。代表研究："
            "Laske et al. (Lab Anim, 2023) 用环境传感器监测实验兔/豚鼠的 welfare 指标。"
        ),
        "hardware_stack": {
            "sensors": ["SHT40 温湿度", "PIR 活动传感", "ICS-43434 I2S 数字麦克风"],
            "mcu": "ESP32-S3 (含 I2S 和蓝牙)",
            "connectivity": "WiFi / Zigbee（Hub 场景）",
            "power": "USB-C 或 18650 电池 ≈ 3 个月",
        },
        "ai_models": [
            {"name": "YAMNet 声学事件分类", "purpose": "咀嚼/呼吸/异常声检出"},
            {"name": "LSTM 活动周期异常", "purpose": "日夜节律偏移识别"},
            {"name": "DBSCAN 聚类", "purpose": "多动物活动事件归因"},
        ],
        "reference_github": [
            {"repo": "esphome/esphome", "desc": "环境传感器 ESP 固件"},
            {"repo": "tensorflow/models", "desc": "YAMNet 预训练声学分类"},
            {"repo": "home-assistant/core", "desc": "HA 温湿度/PIR 集成"},
        ],
    },
    "perch_scale": {
        "display": "栖架体重秤",
        "sensing_feasibility_score": 9.0,
        "home_scene_fit_score": 9.0,
        "cost_power_score": 8.0,
        "data_stability_score": 8.0,
        "user_adoption_score": 9.0,
        "form_factor_rationale": "宠物鸟天然站立在栖架，体重是最关键健康指标，可完全被动采集",
        "consumer_analogs": ["Dr. Squawk Perch Scale", "Bonka Bird Toys Scale Perch"],
        "sensing_maturity_label": "小批量商业化",
        "sensing_maturity_score": 6.0,
        "requires_blood_draw": False,
        "requires_urine_sample_by_human": False,
        "requires_shaving": False,
        "requires_electrode": False,
        "sensor_unit_cost_usd": 20,
        "regulatory_tier": "wellness",
        "tech_barrier": "多只鸟同时站立时归因；栖架设计兼容性",
        "user_barrier": "无（被动采集）",
        "business_barrier": "鸟类宠物市场规模相对小，渠道分散",
        "technical_approach": (
            "栖架内嵌 load cell，鸟站立时被动读取体重；结合昼夜节律滤波稳定基线。"
            "鸟类代谢快，5% 体重下降即可能是严重疾病信号。代表研究：Bauck et al. "
            "(JAMS, 2019) 综述了栖架秤在鹦鹉体重监测的临床价值。"
        ),
        "hardware_stack": {
            "sensors": ["单/双 HX711 + 小型 load cell (±0.05g)"],
            "mcu": "ESP32-C3 低功耗",
            "connectivity": "WiFi / BLE",
            "power": "USB-C 或 2×AA ≈ 6 个月",
        },
        "ai_models": [
            {"name": "Prophet / 滑窗均值", "purpose": "体重基线与趋势"},
            {"name": "K-means 多鸟归因", "purpose": "重量聚类区分个体"},
            {"name": "Z-score 异常点", "purpose": "5% 体重下降告警"},
        ],
        "reference_github": [
            {"repo": "sparkfun/HX711_Arduino_Library", "desc": "load cell 基础固件"},
            {"repo": "facebook/prophet", "desc": "体重趋势建模"},
            {"repo": "esphome/esphome", "desc": "栖架设备集成"},
        ],
    },
}

# ── 信号 → 适配 form_factor 映射 ───────────────────────────────────────────

_SIGNAL_FF_MAP: dict[str, list[str]] = {
    "polyuria": ["smart_litterbox", "smart_water_bowl"],
    "polydipsia": ["smart_water_bowl", "smart_litterbox"],
    "weight_loss": ["smart_food_bowl", "smart_scale", "perch_scale"],
    "weight_gain": ["smart_food_bowl", "smart_scale", "perch_scale"],
    "polyphagia": ["smart_food_bowl"],
    "reduced_food_intake": ["smart_food_bowl", "cage_sensor"],
    "litterbox_frequency_change": ["smart_litterbox", "cage_sensor"],
    "stranguria": ["smart_litterbox"],
    "gait_change": ["camera_vision", "smart_collar", "cage_sensor"],
    "reduced_jumping": ["camera_vision", "smart_collar"],
    "reduced_activity": ["camera_vision", "smart_collar", "cage_sensor"],
    "behavior_change": ["camera_vision", "cage_sensor"],
}

# ── 疾病先验 → 临床价值分 ──────────────────────────────────────────────────


def _clinical_value(prevalence: float | None) -> float:
    if prevalence is None:
        return 4.0
    if prevalence >= 0.35:
        return 10.0
    if prevalence >= 0.15:
        return 8.0
    if prevalence >= 0.05:
        return 6.0
    return 4.0


_SPECIES_PRIORS_FILE = {
    "cat": "feline_disease_priors.yaml",
    "dog": "canine_disease_priors.yaml",
    "rabbit": "rabbit_disease_priors.yaml",
    "bird": "bird_disease_priors.yaml",
    "small_mammal": "small_mammal_disease_priors.yaml",
}


def _load_disease_priors(species: list[str]) -> list[dict]:
    """按物种加载对应疾病先验；多物种时合并去重（按 name 去重）。"""
    seen: set[str] = set()
    result: list[dict] = []
    for sp in species:
        fname = _SPECIES_PRIORS_FILE.get(sp)
        if not fname:
            continue
        path = settings.references_dir / fname
        if not path.exists():
            continue
        for entry in yaml.safe_load(path.read_text()) or []:
            key = entry.get("name", "")
            if key not in seen:
                seen.add(key)
                result.append(entry)
    return result


def _normalize(s: str) -> str:
    """统一分隔符：下划线/连字符 → 空格，方便字符串包含匹配。"""
    return s.replace("_", " ").replace("-", " ").lower()


def _disease_relevance(disease: dict, q: QuerySchema) -> float:
    """计算疾病和 query 的相关度（0-1）。"""
    score = 0.0
    disease_name = _normalize(disease.get("name", ""))
    display = disease.get("display", "")          # 含中文，保持原样
    display_norm = _normalize(display)
    venom = _normalize(disease.get("venom", ""))
    core_signals_text = " ".join(_normalize(s) for s in disease.get("core_signals", []))

    # primary 可能是英文下划线形式 or 中文；"None" 字符串视为空
    raw_primary = q.condition.primary or ""
    primary = _normalize(raw_primary) if raw_primary.lower() != "none" else ""
    if primary:
        for term in (disease_name, display_norm, venom):
            if primary in term or term in primary:
                score += 0.6
                break

    for mesh in q.condition.mesh_terms:
        m = _normalize(mesh)
        # 直接匹配
        if m in venom or m in disease_name or m in display_norm:
            score += 0.3
            break
        # 词级匹配：mesh 词出现在 core_signals 中（e.g. "body weight" ↔ "weight gain"）
        for word in m.split():
            if len(word) > 3 and word in core_signals_text:
                score += 0.2
                break
        else:
            continue
        break

    # 中文 raw_query 做字符级子串匹配（中文无空格分词）
    raw = q.raw_query
    if any(ord(c) > 0x4E00 for c in raw):
        # 含中文：对 display（含中文）做 2~5 字符片段子串检查
        for start in range(len(raw)):
            for length in range(2, min(6, len(raw) - start + 1)):
                chunk = raw[start:start + length]
                if all(ord(c) > 0x4E00 for c in chunk) and chunk in display:
                    score += 0.15
                    break
            else:
                continue
            break
    else:
        for word in raw.lower().split():
            if len(word) <= 2:
                continue
            if word in disease_name or word in display_norm or word in venom:
                score += 0.1
                break

    return min(1.0, score)


def _top_factor(breakdown: list) -> str:
    if not breakdown:
        return "—"
    return max(breakdown, key=lambda b: b.contribution).factor


def generate_directions(
    q: QuerySchema,
    papers: list[Paper],
    repos: list[Repo],
    top_n: int = 6,
) -> list[dict[str, Any]]:
    """从 disease_priors × form_factors 生成候选方向列表。

    返回的 direction dict 包含：
    - L5 模板需要的全部字段
    - product_score.yaml 的所有 extractor 字段
    - product_score hard_penalty 的所有 when 条件字段
    """
    diseases = _load_disease_priors(q.species)
    directions: list[dict[str, Any]] = []

    # 判断是否为"广撒网"查询：condition 为空或仅识别到物种词 → 返回所有高患病率疾病
    no_primary = not (q.condition.primary and q.condition.primary.lower() != "none")
    only_species_mesh = all(
        _normalize(m) in {"cats", "dogs", "rabbits", "birds", "rodentia", "guinea pigs", "reptiles"}
        for m in q.condition.mesh_terms
    ) if q.condition.mesh_terms else True
    broad_query = no_primary and only_species_mesh
    # 广查询兜底：给所有物种疾病一个基础相关性，按 senior_prevalence 排序
    broad_base = {}
    if broad_query:
        for d in diseases:
            prev = d.get("senior_prevalence") or 0
            # 高发病率的疾病优先（>=30% 基础分 0.5，>=10% 0.3，其他 0.15）
            if prev >= 0.3:
                broad_base[d.get("name")] = 0.5
            elif prev >= 0.1:
                broad_base[d.get("name")] = 0.3
            else:
                broad_base[d.get("name")] = 0.15

    top_papers = papers[:3]
    approaches = [
        {
            "title": p.title,
            "top_paper_doi": p.doi,
            "description": (
                (p.semantic_tldr or p.abstract[:180])
                if (p.semantic_tldr or p.abstract)
                else "（摘要缺失）"
            ),
            "top_repo": (
                p.code_url.rstrip("/").split("github.com/")[-1]
                if p.code_url
                else None
            ),
        }
        for p in top_papers
    ]

    for disease in diseases:
        relevance = _disease_relevance(disease, q)
        # 广查询模式下用 broad_base 兜底
        if broad_query:
            relevance = max(relevance, broad_base.get(disease.get("name"), 0.15))
        if relevance < 0.05:
            continue

        feasibility = disease.get("home_monitoring_feasibility", "low")
        prevalence = disease.get("senior_prevalence")
        core_signals = disease.get("core_signals", [])

        # 候选 form_factor：先取 consumer_products，再由信号映射补充
        candidate_ff: list[str] = list(disease.get("consumer_products", []))
        for sig in core_signals:
            for ff in _SIGNAL_FF_MAP.get(sig, []):
                if ff not in candidate_ff:
                    candidate_ff.append(ff)

        if not candidate_ff:
            candidate_ff = ["camera_vision"]

        feas_map = {"high": 8.0, "medium": 6.0, "low": 3.0}
        data_stability = feas_map.get(feasibility, 5.0)

        # 规范化别名（如 YAML 里的 smart_collar_imu → smart_collar）
        _FF_ALIASES = {"smart_collar_imu": "smart_collar"}
        candidate_ff = [_FF_ALIASES.get(f, f) for f in candidate_ff]
        # 去重保序
        candidate_ff = list(dict.fromkeys(candidate_ff))

        for ff_key in candidate_ff[:2]:
            profile = FORM_FACTOR_PROFILES.get(ff_key)
            if not profile:
                continue

            direction: dict[str, Any] = {
                # 标识
                "name": f"{disease['display']} · {profile['display']}",
                "species": q.species,
                "form_factor": ff_key,
                "disease_display": disease["display"],
                "disease_name": disease.get("name", ""),
                "disease_code": disease.get("venom", "—"),
                "senior_prevalence": prevalence,
                "early_detection_months": disease.get("early_detection_value_months", 6),
                "core_signals": core_signals,
                "aux_signals": [],
                "approaches": approaches,
                # product_score extractor 字段
                "clinical_value_score": _clinical_value(prevalence),
                "sensing_feasibility_score": profile["sensing_feasibility_score"],
                "home_scene_fit_score": profile["home_scene_fit_score"],
                "data_stability_score": data_stability,
                "user_adoption_score": profile["user_adoption_score"],
                "cost_power_score": profile["cost_power_score"],
                # hard_penalty when 条件字段
                "requires_blood_draw": profile["requires_blood_draw"],
                "requires_urine_sample_by_human": profile["requires_urine_sample_by_human"],
                "requires_shaving": profile["requires_shaving"],
                "requires_electrode": profile["requires_electrode"],
                "sensor_unit_cost_usd": profile["sensor_unit_cost_usd"],
                "regulatory_tier": profile["regulatory_tier"],
                # 显示字段（L5 模板用）
                "sensing_maturity_label": profile["sensing_maturity_label"],
                "sensing_maturity_score": profile["sensing_maturity_score"],
                "consumer_analogs": profile["consumer_analogs"],
                "form_factor_rationale": profile["form_factor_rationale"],
                "tech_barrier": profile["tech_barrier"],
                "user_barrier": profile["user_barrier"],
                "business_barrier": profile["business_barrier"],
                "interpretability_note": f"{disease['display']}监测信号可被兽医直接解读",
                "verdict_hint": (
                    "consumer_ready"
                    if feasibility == "high"
                    else "research_valuable_but_hard"
                ),
                "timeline_now": feasibility in ("high", "medium"),
                "timeline_1_2y": feasibility != "low",
                "timeline_3_5y": feasibility == "low",
                # 内部排序字段（不渲染）
                "_disease_relevance": relevance,
            }
            directions.append(direction)

    directions.sort(key=lambda d: d["_disease_relevance"], reverse=True)
    return directions[:top_n]
