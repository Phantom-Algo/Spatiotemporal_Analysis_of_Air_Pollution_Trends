# 第31组作业1数据说明

## 原始数据

[ChinaVis 2021 官方赛题](https://chinavis.org/2021/challenge.html) 指定了 2013—2018 年中国高分辨率大气污染再分析开放数据。竞赛原入口在作业实施时未返回数据，原始文件取自数据作者在 Science Data Bank 发布的版本。发布来源及数据结构见 [Kong 等的 CAQRA 数据论文第 5 节](https://essd.copernicus.org/articles/13/529/2021/#section5)。

| 放在 `data/raw/` 的文件 | 发布来源 | 用途 |
| --- | --- | --- |
| `CN-Reanalysis-monthly.zip` | [月均和年均版 V2](https://www.scidb.cn/detail?dataSetId=712258947691577344&version=V2) · [下载月均包](https://china.scidb.cn/download?fileId=6131bb482462106e6ea49d38) | 84 个文件，使用 2013—2018 年的 72 个月 |
| `CN-Reanalysis-yearly.zip` | [月均和年均版 V2](https://www.scidb.cn/detail?dataSetId=712258947691577344&version=V2) · [下载年均包](https://china.scidb.cn/download?fileId=6131bb3f2462106e6ea49d37) | 7 个文件，使用 2013—2018 年的 6 年 |
| `CN-Reanalysis20130101-hours00-08.zip` | [小时版 V2](https://www.scidb.cn/detail?dataSetId=696756084735475712&version=V2) · [下载 2013 年 1 月 1 日样本](https://china.scidb.cn/download?fileId=5ef02ca55e972d3ff4002504) | 北京时间 0 至 8 时，共 9 个文件。整日包传输中断后，将已完整接收并通过 ZIP CRC 核对的原始 NetCDF 重新打包。 |
| `CAQRA-hourly-README.txt` | [发布方原始数据字典](https://www.scidb.cn/api/sdb-download-service/downloadFileMole?fileId=642538339870236416bbf2be) | 时区、变量及投影说明 |

原始数据目录由 Git 忽略。可用上表链接恢复月均包、年均包和原始数据字典。若下载完整小时包，可从 ZIP 中提取北京时间 00 至 08 时的 9 个 `CN-Reanalysis20130101HH.nc` 文件，将它们压缩到 `CN-Reanalysis20130101-hours00-08.zip` 的根目录。

## 复现处理

从项目根目录运行以下命令。已具备相同 Python 依赖时，也可直接用当前解释器运行脚本。

```sh
uv run --with-requirements backend/requirements-assignment1.txt backend/scripts/prepare_caqra.py
```

脚本读入压缩包，校验 2013—2018 年的 72 个月、6 年和样本日的 0 至 8 时连续且无重复，并检查所有入选文件使用同一套经纬度坐标。使用三个经纬度窗口，边界按西、南闭合和东、北开放处理。

| 窗口 | 东经 | 北纬 |
| --- | --- | --- |
| 京津冀 `BTH` | [113°, 120°) | [36°, 42°) |
| 长三角 `YRD` | [116°, 122°) | [28°, 34°) |
| 珠三角 `PRD` | [111°, 115°) | [21°, 24°) |

窗口统计的对象是矩形内模型网格，可能含水域和周边地区。脚本只保留经纬度合法、六种污染物均有限且非负的记录。六种浓度均使用同一组有效格点，对格点等权计算空间均值。保留有效的高浓度值，不插补缺测。CO 按数据论文用 mg/m³，其他污染物用 µg/m³。部分月均和年均文件的 CO 属性写成 `ug/m3`，该属性与论文及数值量级不一致，处理程序保留 CO 原数值并在输出列名标明 mg/m³。气象变量保留于原始文件。

## 输出与字段

| `data/processed/` 文件 | 记录及键 |
| --- | --- |
| `grid_month.parquet` | 按 `month` 和 `grid_id` 唯一标识网格记录，另有 `region`、`longitude`、`latitude` 和六种浓度。零基 `grid_id` 等于行号乘以 432 再加列号。 |
| `region_month.csv`、`region_year.csv`、`region_hour.csv` | 按 `period` 和 `region` 唯一标识区域记录。包含候选与有效格点数、六种污染物的空间均值和 `pm25_p90_ug_m3`。小时标签含北京时间偏移 `+08:00`。 |
| `annual_comparison.csv` | 按 `year` 和 `region` 对照按各月天数加权的区域均值与发布方年均值，逐污染物记录两者和差值。 |
| `quality.json` | 源文件数、时段筛除数、网格维度与筛选计数。记录数分母是筛除 2019 年后进入网格筛选的记录数。 |

三幅报告插图由同一次脚本运行生成，位于 `data/figures/`。结果表和插图均可复现，目录由 Git 忽略。
