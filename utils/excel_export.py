import os
import config
from datetime import datetime

def export_to_excel(records, output_dir=None, month: str = None):
    """
    将停车记录导出为 Excel 文件
    
    Args:
        records: 包含字典的列表，每个字典是一条停车记录
        output_dir: 输出目录
    
    Returns:
        str: 导出文件的完整路径
    """
    if output_dir is None:
        output_dir = os.path.join(config.DATA_DIR, "reports")

    if not records:
        return None
        
    # 确保目录存在
    os.makedirs(output_dir, exist_ok=True)
    
    # 生成文件名 (例如: parking_report_20251211_143000.xlsx)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"parking_report_{timestamp}.xlsx"
    filepath = os.path.join(output_dir, filename)
    
    try:
        import pandas as pd
    except Exception:
        return None
    df = pd.DataFrame(records)

    def _duration_to_minutes(s: str) -> int:
        try:
            if not isinstance(s, str) or not s:
                return 0
            h = 0
            m = 0
            if "小时" in s:
                h = int(s.split("小时")[0])
                rest = s.split("小时")[1]
                if "分" in rest:
                    m = int(rest.split("分")[0])
            elif "分" in s:
                m = int(s.split("分")[0])
            return h * 60 + m
        except Exception:
            return 0

    df['duration_minutes'] = df['duration'].apply(_duration_to_minutes)

    grouped = df.groupby('plate', as_index=False).agg({
        'duration_minutes': 'sum',
        'cost': 'sum'
    })

    grouped['在场时间'] = grouped['duration_minutes'].apply(lambda x: f"{int(x // 60)}小时{int(x % 60)}分")
    grouped['总费用'] = grouped['cost'].round(2)
    grouped['序号'] = range(1, len(grouped) + 1)
    grouped = grouped.rename(columns={'plate': '车牌号'})
    grouped = grouped[['序号', '车牌号', '在场时间', '总费用']]

    total_entries = len(records)
    total_income = float(df['cost'].fillna(0).sum())

    summary_row = pd.DataFrame([
        {
            '序号': '',
            '车牌号': '汇总',
            '在场时间': '',
            '总费用': round(total_income, 2)
        }
    ])

    export_df = pd.concat([grouped, summary_row], ignore_index=True)

    try:
        with pd.ExcelWriter(filepath, engine='openpyxl') as writer:
            export_df.to_excel(writer, index=False, sheet_name='月报')
            meta_df = pd.DataFrame([
                {
                    '当前月份': month or '',
                    '本月总入库车辆数': total_entries,
                    '车场总收入': round(total_income, 2)
                }
            ])
            meta_df.to_excel(writer, index=False, sheet_name='汇总')
        return filepath
    except Exception as e:
        print(f"[Excel] 导出失败: {e}")
        return None
