from datetime import datetime
import math
import config

class BillingSystem:
    def __init__(self, hourly_rate=None, free_minutes=None, unit_minutes=None, billing_mode=None, daily_cap=None):
        self.hourly_rate = hourly_rate if hourly_rate is not None else config.HOURLY_RATE
        self.free_minutes = free_minutes if free_minutes is not None else config.FREE_MINUTES
        self.unit_minutes = unit_minutes if unit_minutes is not None else getattr(config, "CHARGE_UNIT_MINUTES", 30)
        self.billing_mode = billing_mode if billing_mode is not None else getattr(config, "BILLING_MODE", "unit")
        self.daily_cap = daily_cap if daily_cap is not None else getattr(config, "DAILY_CAP", None)

    def calculate_cost(self, entry_time_str, exit_time_str):
        try:
            fmt = "%Y-%m-%d %H:%M:%S"
            t1 = datetime.strptime(entry_time_str, fmt)
            t2 = datetime.strptime(exit_time_str, fmt)
            delta = t2 - t1
            total_seconds = delta.total_seconds()
            if total_seconds < 0:
                return 0.0, "时间错误"
            d_hours = int(total_seconds // 3600)
            d_minutes = int((total_seconds % 3600) // 60)
            duration_str = f"{d_hours}小时{d_minutes}分"
            total_minutes = int(math.floor(total_seconds / 60))
            billable_minutes = max(0, total_minutes - int(self.free_minutes))
            if billable_minutes == 0:
                cost = 0.0
            else:
                if str(self.billing_mode).lower() == "per_minute":
                    cost = round((self.hourly_rate / 60.0) * billable_minutes, 2)
                else:
                    units = math.ceil(billable_minutes / int(self.unit_minutes))
                    cost = round(units * (self.hourly_rate * int(self.unit_minutes) / 60.0), 2)
            if self.daily_cap is not None:
                try:
                    cap = float(self.daily_cap)
                    if cost > cap:
                        cost = cap
                except:
                    pass
            return cost, duration_str
        except Exception as e:
            print(f"[Billing] 计费计算出错: {e}")
            return 0.0, "计算错误"
