import pandas as pd
import numpy as np
from scipy import stats
from datetime import datetime, timedelta
import matplotlib.pyplot as plt
import seaborn as sns
from typing import Dict, List, Any, Optional
import logging

logger = logging.getLogger(__name__)


class AdvancedAnalytics:
    def __init__(self, df: pd.DataFrame):
        self.df = df.copy()
        self._prepare_data()

    def _prepare_data(self):
        """Prepare data for analysis"""
        if self.df.empty:
            return

        # Ensure datetime
        if 'created_at' in self.df.columns:
            self.df['created_at'] = pd.to_datetime(self.df['created_at'])
            self.df['date'] = self.df['created_at'].dt.date
            self.df['hour'] = self.df['created_at'].dt.hour
            self.df['day_of_week'] = self.df['created_at'].dt.day_name()

        # Calculate derived metrics
        if all(col in self.df.columns for col in ['likes', 'comments', 'shares']):
            self.df['engagement'] = self.df['likes'] + self.df['comments'] + self.df['shares']

        if 'impressions' in self.df.columns:
            self.df['engagement_rate'] = (self.df['engagement'] / self.df['impressions']) * 100

    def best_posting_times(self) -> Dict[str, Any]:
        """Analyze best times to post based on engagement"""
        if self.df.empty:
            return {"error": "No data available"}

        try:
            # Analyze by hour
            hourly_engagement = self.df.groupby('hour')['engagement'].agg(['mean', 'count']).reset_index()
            hourly_engagement = hourly_engagement.rename(columns={'mean': 'avg_engagement', 'count': 'post_count'})

            # Analyze by day of week
            daily_engagement = self.df.groupby('day_of_week')['engagement'].agg(['mean', 'count']).reset_index()
            daily_engagement = daily_engagement.rename(columns={'mean': 'avg_engagement', 'count': 'post_count'})

            # Best performing hour
            best_hour_row = hourly_engagement.loc[hourly_engagement['avg_engagement'].idxmax()]
            best_hour = {
                'hour': int(best_hour_row['hour']),
                'avg_engagement': float(round(best_hour_row['avg_engagement'], 2)),
                'post_count': int(best_hour_row['post_count'])
            }

            # Best performing day
            best_day_row = daily_engagement.loc[daily_engagement['avg_engagement'].idxmax()]
            best_day = {
                'day': best_day_row['day_of_week'],
                'avg_engagement': float(round(best_day_row['avg_engagement'], 2)),
                'post_count': int(best_day_row['post_count'])
            }

            return {
                'hourly_analysis': hourly_engagement.to_dict('records'),
                'daily_analysis': daily_engagement.to_dict('records'),
                'best_posting_hour': best_hour,
                'best_posting_day': best_day,
                'recommendation': f"Post around {best_hour['hour']}:00 on {best_day['day']}s for maximum engagement"
            }

        except Exception as e:
            logger.error(f"Error in best_posting_times: {e}")
            return {"error": "Error analyzing posting times"}

    def campaign_comparison(self) -> Dict[str, Any]:
        """Compare engagement between different campaigns using t-test"""
        if self.df.empty or 'campaign' not in self.df.columns:
            return {"error": "No campaign data available"}

        try:
            # Get campaigns with sufficient data
            campaign_engagement = self.df.groupby('campaign')['engagement'].apply(list).to_dict()
            campaigns_with_data = {k: v for k, v in campaign_engagement.items() if len(v) >= 2 and k}

            if len(campaigns_with_data) < 2:
                return {"error": "Need at least 2 campaigns with sufficient data"}

            results = {}
            campaign_names = list(campaigns_with_data.keys())

            # Perform t-test between all campaign pairs
            for i in range(len(campaign_names)):
                for j in range(i + 1, len(campaign_names)):
                    camp1, camp2 = campaign_names[i], campaign_names[j]
                    t_stat, p_value = stats.ttest_ind(
                        campaigns_with_data[camp1],
                        campaigns_with_data[camp2],
                        equal_var=False
                    )

                    key = f"{camp1}_vs_{camp2}"
                    results[key] = {
                        't_statistic': float(round(t_stat, 3)),
                        'p_value': float(round(p_value, 3)),
                        'significant': p_value < 0.05,
                        'interpretation': 'Significant difference' if p_value < 0.05 else 'No significant difference'
                    }

            # Overall campaign performance
            campaign_stats = self.df.groupby('campaign').agg({
                'engagement': ['mean', 'count'],
                'engagement_rate': 'mean'
            }).round(2)

            return {
                'pairwise_comparisons': results,
                'campaign_performance': campaign_stats.to_dict(),
                'top_campaign': campaign_stats['engagement']['mean'].idxmax()
            }

        except Exception as e:
            logger.error(f"Error in campaign_comparison: {e}")
            return {"error": "Error comparing campaigns"}

    def growth_analysis(self) -> Dict[str, Any]:
        """Analyze weekly/monthly growth trends with moving averages"""
        if self.df.empty or 'created_at' not in self.df.columns:
            return {"error": "No date data available"}

        try:
            # Resample by week and month
            self.df.set_index('created_at', inplace=True)

            weekly_engagement = self.df['engagement'].resample('W').sum()
            monthly_engagement = self.df['engagement'].resample('M').sum()

            # Calculate moving averages
            weekly_ma = weekly_engagement.rolling(window=3, min_periods=1).mean()
            monthly_ma = monthly_engagement.rolling(window=2, min_periods=1).mean()

            # Calculate growth rates
            weekly_growth = weekly_engagement.pct_change().fillna(0) * 100
            monthly_growth = monthly_engagement.pct_change().fillna(0) * 100

            # Overall trends
            avg_weekly_growth = weekly_growth.mean()
            avg_monthly_growth = monthly_growth.mean()

            return {
                'weekly_engagement': weekly_engagement.to_dict(),
                'monthly_engagement': monthly_engagement.to_dict(),
                'weekly_moving_average': weekly_ma.to_dict(),
                'monthly_moving_average': monthly_ma.to_dict(),
                'weekly_growth_rates': weekly_growth.to_dict(),
                'monthly_growth_rates': monthly_growth.to_dict(),
                'average_weekly_growth': float(round(avg_weekly_growth, 2)),
                'average_monthly_growth': float(round(avg_monthly_growth, 2)),
                'trend': 'Growing' if avg_weekly_growth > 0 else 'Declining'
            }

        except Exception as e:
            logger.error(f"Error in growth_analysis: {e}")
            return {"error": "Error analyzing growth trends"}
        finally:
            self.df.reset_index(inplace=True)

    def engagement_segmentation(self) -> Dict[str, Any]:
        """Segment posts into high/medium/low engagement groups"""
        if self.df.empty or 'engagement' not in self.df.columns:
            return {"error": "No engagement data available"}

        try:
            engagement = self.df['engagement']

            # Calculate percentiles for segmentation
            low_threshold = engagement.quantile(0.33)
            high_threshold = engagement.quantile(0.67)

            def segment_engagement(val):
                if val <= low_threshold:
                    return 'low'
                elif val <= high_threshold:
                    return 'medium'
                else:
                    return 'high'

            self.df['engagement_segment'] = engagement.apply(segment_engagement)

            segment_stats = self.df.groupby('engagement_segment').agg({
                'engagement': ['count', 'mean', 'std'],
                'likes': 'mean',
                'comments': 'mean',
                'shares': 'mean'
            }).round(2)

            # Characteristics of high-performing posts
            high_performing = self.df[self.df['engagement_segment'] == 'high']
            high_performing_insights = {
                'avg_length': high_performing[
                    'content'].str.len().mean() if 'content' in high_performing.columns else 0,
                'common_campaigns': high_performing['campaign'].value_counts().head(
                    3).to_dict() if 'campaign' in high_performing.columns else {},
                'best_times': high_performing['hour'].value_counts().head(
                    3).to_dict() if 'hour' in high_performing.columns else {}
            }

            return {
                'segmentation_thresholds': {
                    'low': float(low_threshold),
                    'medium': float(high_threshold)
                },
                'segment_distribution': self.df['engagement_segment'].value_counts().to_dict(),
                'segment_statistics': segment_stats.to_dict(),
                'high_performing_insights': high_performing_insights
            }

        except Exception as e:
            logger.error(f"Error in engagement_segmentation: {e}")
            return {"error": "Error segmenting engagement"}