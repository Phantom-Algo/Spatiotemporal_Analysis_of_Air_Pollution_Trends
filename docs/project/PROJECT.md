# 项目介绍

## 项目概述

这是「可视化技术」课程的大作业，作业选题为 [ChinaVis 2021 数据可视分析赛道的大气污染时空态势分析](https://chinavis.org/2021/challenge.html)。项目利用可视分析技术研究大气污染的空间分布和时间变化。

## 技术栈与目录结构

- `frontend/` 为 Vue 3 与 TypeScript 前端目录。
- `backend/` 为 Python 后端目录。作业 1 数据处理入口位于 `backend/scripts/prepare_caqra.py`。
- `data/` 保存下载的原始包、处理结果和报告插图。
- `report/` 保存课程作业的 Word 报告。

## 本地运行

作业 1 的数据来源、环境依赖及处理命令见 [数据说明的复现处理](../../data/README.md#复现处理)。

## 验证与交付

作业 1 在读取数据时检查时间覆盖、网格一致性与筛选计数。处理结果的文件与字段见 [数据说明的输出与字段](../../data/README.md#输出与字段)。

## 文档入口

- [开发文档](../dev/README.md)
- [Agent 项目特殊要求](../../RULES.md)
