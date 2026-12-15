import re
from pathlib import Path

import pandas as pd

R = Path("datasets/srilanka")
iw = pd.read_csv(R / "Imagewise_Data.csv")
iw["dx"] = iw["Clinical Diagnosis"].astype(str).str.strip()


def map5(d: str) -> str:
    s = d.lower().replace(" ", "")
    # 先判组合诊断：白斑 + OSF 归 OSF（更重）
    if ("leuk" in s or "leuko" in s) and ("osf" in s or "submucous" in s):
        return "OSF"
    if "osf" in s or "submucous" in s:
        return "OSF"
    if "cancer" in s or "carcinoma" in s or s in ("oca", "oc"):
        return "OCA"
    if "leuk" in s or "leuko" in s:
        return "OLK"
    if s.startswith("olp") or "lichen" in s:
        return "OLP"
    if "normalmucosa" in s or s == "healthy":
        return "Normal"
    return "Excl"


iw["cls5"] = iw["dx"].apply(map5)
iw["pid"] = iw["Image Name"].apply(lambda n: re.match(r"^([A-Za-z]+-\d+)", n).group(1)
                                   if re.match(r"^([A-Za-z]+-\d+)", n) else n.rsplit("-", 1)[0])

print("=== 五类映射结果 ===")
order = ["Normal", "OLK", "OLP", "OSF", "OCA", "Excl"]
cnt = iw["cls5"].value_counts()
for c in order:
    if c in cnt.index:
        sub = iw[iw["cls5"] == c]
        print(f"  {c:<7} 图片 {cnt[c]:>4}   患者 {sub['pid'].nunique():>3}")
print(f"\n  可用五类合计: {int(iw['cls5'].isin(['Normal','OLK','OLP','OSF','OCA']).sum())} 张")

print("\n=== 归入 OLK 的具体诊断 ===")
print(iw[iw["cls5"] == "OLK"]["dx"].value_counts().to_string())

print("\n=== 归入 OSF 的具体诊断 ===")
print(iw[iw["cls5"] == "OSF"]["dx"].value_counts().to_string())

print("\n=== 排除掉的（前 10）===")
print(iw[iw["cls5"] == "Excl"]["dx"].value_counts().head(10).to_string())

# 患者是否跨类
p2c = iw.groupby("pid")["cls5"].nunique()
print(f"\n跨类别的患者数: {(p2c > 1).sum()} / {iw['pid'].nunique()}")

# 与现有数据对比
print("\n=== 与我们现有数据对比 ===")
print(f"{'类别':<8}{'现有':>8}{'斯里兰卡':>10}{'合计':>8}")
ours = {"Normal": 286, "OLK": 253, "OLP": 310, "OSF": 225, "OCA": 274}
for c in order[:5]:
    n = int(cnt.get(c, 0))
    print(f"{c:<8}{ours[c]:>8}{n:>10}{ours[c]+n:>8}")
