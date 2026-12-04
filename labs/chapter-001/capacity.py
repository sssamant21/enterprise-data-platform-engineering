"""Illustrative logical payload model, not physical infrastructure sizing."""
import argparse
import math


def calculate(total_tb, history_years, online_years, historical_active_fraction=0):
    values = (total_tb, history_years, online_years, historical_active_fraction)
    if not all(math.isfinite(v) for v in values):
        raise ValueError('All inputs must be finite')
    if total_tb < 0 or history_years <= 0 or not 0 <= online_years <= history_years:
        raise ValueError('Invalid volume or time window')
    if not 0 <= historical_active_fraction <= 1:
        raise ValueError('Historical active fraction must be between 0 and 1')
    recent = total_tb * (online_years / history_years)
    historical = total_tb - recent
    active = historical * historical_active_fraction
    return {'recent': recent, 'older_active': active,
            'archive': historical - active, 'online': recent + active}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--total-tb', type=float, default=50)
    parser.add_argument('--history-years', type=float, default=10)
    parser.add_argument('--online-years', type=float, default=2)
    parser.add_argument('--historical-active-fraction', type=float, default=0)
    args = parser.parse_args()
    try:
        result = calculate(args.total_tb, args.history_years, args.online_years,
                           args.historical_active_fraction)
    except ValueError as exc:
        parser.error(str(exc))
    for key, value in result.items():
        print(f'{key}: {value:.2f} TB')


if __name__ == '__main__':
    main()
