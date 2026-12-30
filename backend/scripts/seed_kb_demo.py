"""Seed local demonstration notes via authenticated public APIs."""
import argparse

import httpx

from scripts.configure import STAFF_NAMES, staff_environment, staff_passwords
from scripts.seed_breast_demo import login

NOTICE = "演示资料，不替代指南/医生面诊"
NOTES = [
    ("public", "乳腺复查准备", "复查前可整理既往报告、影像和想咨询的问题，按预约通知核对时间、地点和所需材料。"),
    ("public", "化疗期间饮食记录", "化疗期间饮食注意事项可在复诊时询问医生。可记录食欲、进食变化及不适，供面诊时沟通。"),
    ("public", "随访计划与反馈", "打开随访计划查看待办事项，完成后按实际情况填写反馈。对计划有疑问时请联系医护人员。"),
    ("clinical_staff", "病理复核流程", "病理复核演示中，核对报告来源、标本类型与受体字段。遇到记录冲突时保留原始依据并交由医生复核。"),
    ("clinical_staff", "分诊与随访交接", "分诊交接时核对待复核事项、随访计划和反馈状态，区分已确认记录和待补充资料。"),
    ("public", "BI-RADS 分级通俗说明", "BI-RADS 是影像报告中的评估分类。阅读时先看检查部位和左右侧，再对照结论与建议。例如看到 BI-RADS 4A，可记录医生建议补充哪项检查、何时安排。影像分级本身不能代替病理诊断。"),
    ("public", "乳腺日常筛查与就诊准备", "就诊前按时间整理既往超声、乳腺摄影报告和原始影像。记录近期变化出现的时间、位置和持续情况，准备家族史与用药清单。向医生确认适合自己的筛查方式和下一次检查时间。"),
    ("public", "术后上肢康复与生活护理", "术后可把康复团队示范的动作、活动范围和注意事项写入日记。记录穿衣、梳头时的活动变化和不适，复诊时带上记录。出现新发肿胀或疼痛加重时及时联系手术团队。"),
    ("public", "病理报告常见术语通俗导读", "阅读病理报告时先找标本部位和诊断结论。ER、PR 指激素受体，HER2 是另一项检测指标，Ki-67 与细胞增殖有关。可圈出待补充的检测项目，向医生询问各项结果对后续安排的影响。"),
    ("clinical_staff", "HER2 灰区复核要点", "遇到 HER2 2+ 时，核对免疫组化报告原文、标本来源和检测日期，确认是否有原位杂交补充报告。将待出结果与已确认结论分开记录，标本间结果不一致时提交病理科复核。"),
    ("clinical_staff", "多学科 MDT 讨论前核对清单", "会前核对影像与病理的侧别、取材部位、检查时间及既往干预顺序。列出缺失报告和需要讨论的具体问题。会后分别记录共识、待确认事项、责任科室和跟进时间。"),
    ("clinical_staff", "知识库入库脱敏与质控规范", "仅导入获准使用的通用资料。移除个人标识、联系方式、就诊编号与可追溯链接，逐项核对文件名、标题、标签和正文。复查来源、版本和适用范围，再以目标角色抽查检索片段。"),
]


def seed(client, headers):
    existing = set()
    for offset in (0, 100):
        response = client.get("/v1/kb/documents", headers=headers, params={"limit": 100, "offset": offset})
        response.raise_for_status()
        page = response.json()
        existing.update((d["scope"], d["title"]) for d in page["items"])
        if len(page["items"]) < 100 or len(existing) >= page["total"]:
            break
    added = 0
    for scope, title, text in NOTES:
        if (scope, title) in existing:
            continue
        response = client.post("/v1/kb/documents/note", headers=headers, json={
            "scope": scope, "title": title, "content": text+"\n"+NOTICE, "tags": ["演示资料"], "confirm_no_phi": True})
        if response.status_code == 409 and response.json()["detail"]["code"] == "KB_DUPLICATE":
            continue
        response.raise_for_status()
        added += 1
    return added


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    passwords = staff_passwords(staff_environment(), STAFF_NAMES)
    with httpx.Client(base_url=args.url, trust_env=False) as client:
        added = seed(client, login(client, "clinician", passwords["clinician"]))
    print(f"added={added} skipped={len(NOTES)-added}")


if __name__ == "__main__":
    main()
