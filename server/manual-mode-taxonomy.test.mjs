import test from "node:test";
import assert from "node:assert/strict";
import {
  manualModeTaxonomy,
  manualModeTaxonomyVersion
} from "./manual-mode-taxonomy.mjs";

test("manual mode taxonomy keeps the full v1.0.0 option inventory", () => {
  assert.equal(manualModeTaxonomyVersion, "v1.0.0");
  const counts = Object.fromEntries(
    Object.entries(manualModeTaxonomy).map(([board, items]) => [board, items.length])
  );
  assert.deepEqual(counts, {
    "★ 代码速查（英文缩写 → 中文全称）": 30,
    "A 模式": 5,
    "B 平台与变现": 5,
    "C 形态与集数": 9,
    "D 受众": 6,
    "V 主角三件套": 4,
    "W 节奏与交付确认": 9,
    "E 情绪母题 M": 5,
    "F 底层情绪 EF": 6,
    "G 情绪引擎 NM": 16,
    "H 引擎子类型": 101,
    "I 题材轴 TX": 106,
    "J 题材族 TZ": 69,
    "R 黄金配方 R": 20,
    "S3 卡段节奏型 RT-x": 5,
    "K 冲突对象 CR": 9,
    "L 人物关系位 RL": 29,
    "M 设定层 ST": 19,
    "N 结局 END": 47,
    "S 中老年痛点 PF": 18,
    "O 集尾钩子 H": 24,
    "O2 卡点类型 QT": 6,
    "P 桥段 B": 53,
    "P2 打脸手段 PK": 5,
    "Q 差异化变量槽 VS": 67,
    "T 投流素材点 MS": 24,
    "U 竖屏节拍 BT": 7,
    "X 对标剧库（139）": 139,
    "CH74–CH85 硬红线闸门（现行版新增）": 12
  });
  assert.match(
    manualModeTaxonomy["B 平台与变现"].find((item) => item.code === "平台·视频号").label,
    /本司主投放平台/
  );
  assert.match(
    manualModeTaxonomy["R 黄金配方 R"].find((item) => item.code === "R01").description,
    /PH01 后悔流/
  );
  assert.match(
    manualModeTaxonomy["U 竖屏节拍 BT"].find((item) => item.code === "BT1").description,
    /四段式对应：开局引爆/
  );
});
