import pandas as pd
import numpy as np
from scipy import stats
from .models import Post
import matplotlib.pyplot as plt
import seaborn as sns
import io
import base64
from django.utils import timezone
from typing import Dict, Any, Optional
import logging
from .cache_utils import cache_result, timed_cache, get_cached_analytics_result, cache_analytics_result
import hashlib

# Set up logging
logger = logging.getLogger(__name__)


@timed_cache(timeout=1800)  # Cache for 30 minutes
def get_post_dataframe() -> pd.DataFrame:
    """Convert Post model data into a Pandas DataFrame"""
    try:
        posts = Post.objects.all().values("id", "title", "likes", "comments", "shares", "created_at",
                                          "account__account_name")

        if not posts:
            return pd.DataFrame()

        df = pd.DataFrame(list(posts))

        # Convert to numeric and handle missing values
        numeric_columns = ["likes", "comments", "shares"]
        for col in numeric_columns:
            df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0).astype(int)

        # Calculate engagement
        df["engagement"] = df["likes"] + df["comments"] + df["shares"]

        return df

    except Exception as e:
        logger.error(f"Error in get_post_dataframe: {e}")
        return pd.DataFrame()


@timed_cache(timeout=900)  # Cache for 15 minutes
def basic_stats() -> Dict[str, Any]:
    """Calculate basic statistics for posts"""
    df = get_post_dataframe()

    if df.empty:
        return {"message": "No data available"}

    try:
        stats_dict = {
            "total_posts": len(df),
            "avg_likes": float(round(df["likes"].mean(), 2)),
            "avg_comments": float(round(df["comments"].mean(), 2)),
            "avg_shares": float(round(df["shares"].mean(), 2)),
            "total_likes": int(df["likes"].sum()),
            "total_comments": int(df["comments"].sum()),
            "total_shares": int(df["shares"].sum()),
        }

        # Add engagement stats if available
        if "engagement" in df.columns:
            stats_dict["avg_engagement"] = float(round(df["engagement"].mean(), 2))
            stats_dict["total_engagement"] = int(df["engagement"].sum())
        else:
            stats_dict["avg_engagement"] = 0.0
            stats_dict["total_engagement"] = 0

        # Safely get top post
        if not df.empty and "engagement" in df.columns and "title" in df.columns:
            top_post_idx = df["engagement"].idxmax()
            if pd.notna(top_post_idx):
                top_post = df.loc[top_post_idx]
                top_post_title = top_post["title"]
                stats_dict["top_post"] = str(top_post_title) if pd.notna(top_post_title) else "No title"
                stats_dict["top_post_engagement"] = int(top_post["engagement"])
            else:
                stats_dict["top_post"] = "No top post available"
                stats_dict["top_post_engagement"] = 0
        else:
            stats_dict["top_post"] = "No top post available"
            stats_dict["top_post_engagement"] = 0

        return stats_dict

    except Exception as e:
        logger.error(f"Error in basic_stats: {e}")
        return {"message": "Error calculating statistics"}


@timed_cache(timeout=1800)
def correlation_analysis() -> Dict[str, Any]:
    """Calculate correlation between engagement metrics"""
    df = get_post_dataframe()

    if df.empty or len(df) < 2:
        return {"message": "Not enough data for correlation analysis"}

    try:
        numeric_df = df[["likes", "comments", "shares"]]

        # Check if we have variation in the data
        if numeric_df.std().sum() == 0:
            return {"message": "No variation in data for correlation analysis"}

        corr_matrix = numeric_df.corr()

        # Convert to serializable format
        result = {
            "correlations": {
                col: {
                    row: float(round(corr_matrix.loc[row, col], 3))
                    for row in corr_matrix.index
                }
                for col in corr_matrix.columns
            }
        }
        return result

    except Exception as e:
        logger.error(f"Error in correlation_analysis: {e}")
        return {"message": "Error calculating correlations"}


@timed_cache(timeout=1800)
def hypothesis_test() -> Dict[str, Any]:
    """Perform hypothesis test between likes and comments"""
    df = get_post_dataframe()

    if df.empty or len(df) < 2:
        return {"message": "Not enough data for hypothesis testing"}

    try:
        likes = df["likes"].replace([np.inf, -np.inf], np.nan).dropna()
        comments = df["comments"].replace([np.inf, -np.inf], np.nan).dropna()

        if len(likes) < 2 or len(comments) < 2:
            return {"message": "Not enough valid data for hypothesis testing"}

        # Check if data has variation
        if likes.std() == 0 and comments.std() == 0:
            return {"message": "No variation in data for hypothesis testing"}

        t_stat, p_value = stats.ttest_ind(likes, comments, equal_var=False, nan_policy='omit')

        interpretation = (
            "Significant difference"
            if p_value < 0.05
            else "No significant difference"
        )

        return {
            "t_statistic": float(round(t_stat, 3)),
            "p_value": float(round(p_value, 3)),
            "interpretation": interpretation,
            "test_type": "Independent t-test (likes vs comments)"
        }

    except Exception as e:
        logger.error(f"Error in hypothesis_test: {e}")
        return {"message": "Error performing hypothesis test"}


@timed_cache(timeout=1800)
def get_user_post_dataframe(user) -> pd.DataFrame:
    """Get post data for a specific user"""
    try:
        posts = Post.objects.filter(account__user=user).values(
            "created_at", "likes", "comments", "shares", "title", "account__account_name"
        )

        if not posts:
            return pd.DataFrame(columns=["created_at", "likes", "comments", "shares", "engagement"])

        df = pd.DataFrame(list(posts))

        # Ensure numeric columns
        for col in ["likes", "comments", "shares"]:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int)

        df["engagement"] = df["likes"] + df["comments"] + df["shares"]
        df["created_at"] = pd.to_datetime(df["created_at"], errors="coerce")

        # Remove rows with invalid dates
        df = df.dropna(subset=["created_at"]).sort_values("created_at")

        return df

    except Exception as e:
        logger.error(f"Error in get_user_post_dataframe: {e}")
        return pd.DataFrame()


def generate_plot_image(fig) -> Optional[str]:
    """Convert matplotlib figure to base64 encoded image"""
    try:
        buf = io.BytesIO()
        fig.savefig(
            buf,
            format="png",
            bbox_inches="tight",
            dpi=100,
            facecolor='white',
            transparent=False
        )
        buf.seek(0)
        image_base64 = base64.b64encode(buf.read()).decode("utf-8")
        plt.close(fig)
        buf.close()
        return f"data:image/png;base64,{image_base64}"

    except Exception as e:
        logger.error(f"Error in generate_plot_image: {e}")
        return None


def generate_engagement_trend(df: pd.DataFrame) -> Optional[str]:
    """Generate engagement trend plot"""
    if df.empty or len(df) < 2:
        return None

    try:
        fig, ax = plt.subplots(figsize=(10, 6))
        df_sorted = df.sort_values("created_at")

        # Plot engagement trend
        sns.lineplot(
            data=df_sorted,
            x="created_at",
            y="engagement",
            marker="o",
            ax=ax,
            linewidth=2.5,
            markersize=6,
            color='#2E86AB'
        )

        ax.set_title("Engagement Trend Over Time", fontsize=16, fontweight='bold', pad=20)
        ax.set_xlabel("Date", fontweight='bold', labelpad=10)
        ax.set_ylabel("Total Engagement", fontweight='bold', labelpad=10)

        # Format x-axis dates
        plt.xticks(rotation=45)
        plt.grid(True, alpha=0.3)
        plt.tight_layout()

        return generate_plot_image(fig)

    except Exception as e:
        logger.error(f"Error in generate_engagement_trend: {e}")
        return None


def generate_likes_comments_bar(df: pd.DataFrame) -> Optional[str]:
    """Generate bar chart comparing likes, comments, and shares"""
    if df.empty:
        return None

    try:
        fig, ax = plt.subplots(figsize=(12, 7))

        # Prepare data for plotting
        df_melted = df.melt(
            id_vars="created_at",
            value_vars=["likes", "comments", "shares"],
            var_name="Metric",
            value_name="Count"
        )

        # Format dates for better x-axis labels
        df_melted['date_str'] = df_melted['created_at'].dt.strftime('%m/%d')

        # Create bar plot
        sns.barplot(
            data=df_melted,
            x="date_str",
            y="Count",
            hue="Metric",
            ax=ax,
            palette="viridis"
        )

        ax.set_title("Likes, Comments & Shares Comparison", fontsize=16, fontweight='bold', pad=20)
        ax.set_xlabel("Date", fontweight='bold', labelpad=10)
        ax.set_ylabel("Count", fontweight='bold', labelpad=10)

        plt.xticks(rotation=45)
        plt.legend(title='Metric', title_fontsize='13', fontsize='11')
        plt.grid(True, alpha=0.3, axis='y')
        plt.tight_layout()

        return generate_plot_image(fig)

    except Exception as e:
        logger.error(f"Error in generate_likes_comments_bar: {e}")
        return None


def generate_pie_chart(df: pd.DataFrame) -> Optional[str]:
    """Generate pie chart of engagement distribution"""
    if df.empty:
        return None

    try:
        engagement_data = df[["likes", "comments", "shares"]].sum()

        if engagement_data.sum() == 0:
            return None

        fig, ax = plt.subplots(figsize=(8, 8))

        # Create pie chart with better styling
        colors = ['#FF6B6B', '#4ECDC4', '#45B7D1']
        wedges, texts, autotexts = ax.pie(
            engagement_data,
            labels=engagement_data.index,
            autopct="%1.1f%%",
            startangle=90,
            colors=colors,
            explode=(0.05, 0.05, 0.05)
        )

        # Style the text
        for autotext in autotexts:
            autotext.set_color('white')
            autotext.set_fontweight('bold')

        ax.set_title("Engagement Distribution", fontsize=16, fontweight='bold', pad=20)

        return generate_plot_image(fig)

    except Exception as e:
        logger.error(f"Error in generate_pie_chart: {e}")
        return None


def generate_ai_insight(stats: Dict[str, Any]) -> str:
    """
    Generate a short AI-like summary based on engagement stats.
    This version is rule-based, no external API needed.
    """
    if "message" in stats:
        return "No data yet to generate insights."

    try:
        avg_engagement = stats.get("avg_engagement", 0)
        total_likes = stats.get("total_likes", 0)
        total_comments = stats.get("total_comments", 0)
        total_shares = stats.get("total_shares", 0)
        total_posts = stats.get("total_posts", 0)

        insights = []

        # Overall engagement assessment
        if avg_engagement > 100:
            insights.append("🔥 Exceptional engagement! Your content is resonating strongly with your audience.")
        elif avg_engagement > 50:
            insights.append("👍 Strong performance! Your posts are generating good interaction.")
        elif avg_engagement > 20:
            insights.append("📊 Decent engagement. There's room for growth with some optimization.")
        else:
            insights.append("💡 Engagement needs improvement. Try experimenting with different content formats.")

        # Comments analysis
        comment_ratio = total_comments / total_likes if total_likes > 0 else 0
        if comment_ratio > 0.3:
            insights.append("💬 High comment rate! Your audience is highly engaged in discussions.")
        elif comment_ratio > 0.1:
            insights.append("🗣️ Good conversation starter. Your posts encourage audience interaction.")
        elif total_likes > 0:
            insights.append("💭 Consider asking questions to boost comments and discussions.")

        # Shares analysis
        share_ratio = total_shares / total_likes if total_likes > 0 else 0
        if share_ratio > 0.2:
            insights.append("🚀 Excellent shareability! Your content has strong viral potential.")
        elif share_ratio > 0.05:
            insights.append("📤 Good sharing rate. Your content provides value worth spreading.")
        elif total_likes > 0:
            insights.append("🔍 Focus on creating more share-worthy content to expand your reach.")

        # Post frequency
        if total_posts == 0:
            insights.append("📝 Start posting regularly to build engagement!")
        elif total_posts < 5:
            insights.append("📅 Consider increasing your posting frequency for better visibility.")

        return "\n".join(insights) if insights else "Keep posting and monitoring your performance!"

    except Exception as e:
        logger.error(f"Error in generate_ai_insight: {e}")
        return "Unable to generate insights at this time."


def generate_engagement_heatmap(df: pd.DataFrame) -> Optional[str]:
    """Generate heatmap for posting time vs engagement"""
    if df.empty:
        return None

    try:
        # Extract hour and day of week from created_at
        df_copy = df.copy()
        df_copy['hour'] = df_copy['created_at'].dt.hour
        df_copy['day_of_week'] = df_copy['created_at'].dt.day_name()

        if 'hour' not in df_copy.columns or 'day_of_week' not in df_copy.columns:
            return None

        # Create pivot table for heatmap
        days_order = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
        pivot_data = df_copy.pivot_table(
            values='engagement',
            index='day_of_week',
            columns='hour',
            aggfunc='mean',
            fill_value=0
        )

        # Reindex to maintain day order
        pivot_data = pivot_data.reindex(days_order)

        fig, ax = plt.subplots(figsize=(12, 8))

        # Create heatmap
        sns.heatmap(
            pivot_data,
            annot=True,
            fmt='.0f',
            cmap='YlOrRd',
            linewidths=0.5,
            ax=ax,
            cbar_kws={'label': 'Average Engagement'}
        )

        ax.set_title('Best Times to Post: Engagement Heatmap', fontsize=16, fontweight='bold', pad=20)
        ax.set_xlabel('Hour of Day', fontweight='bold', labelpad=10)
        ax.set_ylabel('Day of Week', fontweight='bold', labelpad=10)

        plt.tight_layout()
        return generate_plot_image(fig)

    except Exception as e:
        logger.error(f"Error generating engagement heatmap: {e}")
        return None


def generate_engagement_histogram(df: pd.DataFrame) -> Optional[str]:
    """Generate histogram/boxplot for engagement distribution"""
    if df.empty or 'engagement' not in df.columns:
        return None

    try:
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6))

        # Histogram
        sns.histplot(data=df, x='engagement', bins=20, ax=ax1, kde=True, color='skyblue')
        ax1.set_title('Engagement Distribution Histogram', fontweight='bold')
        ax1.set_xlabel('Engagement')
        ax1.set_ylabel('Frequency')

        # Boxplot
        sns.boxplot(data=df, y='engagement', ax=ax2, color='lightgreen')
        ax2.set_title('Engagement Distribution Boxplot', fontweight='bold')
        ax2.set_ylabel('Engagement')

        # Add statistics annotations
        avg_engagement = df['engagement'].mean()
        median_engagement = df['engagement'].median()

        ax1.axvline(avg_engagement, color='red', linestyle='--', label=f'Mean: {avg_engagement:.1f}')
        ax1.axvline(median_engagement, color='green', linestyle='--', label=f'Median: {median_engagement:.1f}')
        ax1.legend()

        plt.tight_layout()
        return generate_plot_image(fig)

    except Exception as e:
        logger.error(f"Error generating engagement histogram: {e}")
        return None


def generate_growth_trend_chart(df: pd.DataFrame) -> Optional[str]:
    """Generate growth trend with moving averages"""
    if df.empty or 'created_at' not in df.columns:
        return None

    try:
        # Ensure datetime and sort
        df_sorted = df.sort_values('created_at').copy()
        df_sorted.set_index('created_at', inplace=True)

        # Resample by week
        weekly_engagement = df_sorted['engagement'].resample('W').sum()
        weekly_ma = weekly_engagement.rolling(window=3, min_periods=1).mean()

        fig, ax = plt.subplots(figsize=(12, 6))

        # Plot actual engagement and moving average
        ax.plot(weekly_engagement.index, weekly_engagement.values,
                label='Weekly Engagement', marker='o', linewidth=2, alpha=0.7)
        ax.plot(weekly_ma.index, weekly_ma.values,
                label='3-Week Moving Average', linewidth=3, color='red')

        ax.set_title('Engagement Growth Trends', fontsize=16, fontweight='bold', pad=20)
        ax.set_xlabel('Date', fontweight='bold', labelpad=10)
        ax.set_ylabel('Engagement', fontweight='bold', labelpad=10)

        ax.legend()
        ax.grid(True, alpha=0.3)
        plt.xticks(rotation=45)
        plt.tight_layout()

        return generate_plot_image(fig)

    except Exception as e:
        logger.error(f"Error generating growth trend chart: {e}")
        return None


def generate_campaign_comparison_chart(df: pd.DataFrame) -> Optional[str]:
    """Generate bar chart comparing campaign performance"""
    if df.empty or 'campaign' not in df.columns:
        return None

    try:
        # Calculate campaign statistics
        campaign_stats = df.groupby('campaign').agg({
            'engagement': 'mean',
            'likes': 'mean',
            'comments': 'mean',
            'shares': 'mean'
        }).round(2)

        # Filter campaigns with sufficient data
        campaign_stats = campaign_stats[campaign_stats.index.notna()]
        if campaign_stats.empty:
            return None

        fig, ax = plt.subplots(figsize=(12, 6))

        # Create grouped bar chart
        x_pos = np.arange(len(campaign_stats))
        width = 0.2

        ax.bar(x_pos - width * 1.5, campaign_stats['likes'], width, label='Avg Likes', alpha=0.8)
        ax.bar(x_pos - width / 2, campaign_stats['comments'], width, label='Avg Comments', alpha=0.8)
        ax.bar(x_pos + width / 2, campaign_stats['shares'], width, label='Avg Shares', alpha=0.8)
        ax.bar(x_pos + width * 1.5, campaign_stats['engagement'], width, label='Total Engagement', alpha=0.8)

        ax.set_xlabel('Campaigns', fontweight='bold', labelpad=10)
        ax.set_ylabel('Average Metrics', fontweight='bold', labelpad=10)
        ax.set_title('Campaign Performance Comparison', fontsize=16, fontweight='bold', pad=20)
        ax.set_xticks(x_pos)
        ax.set_xticklabels(campaign_stats.index, rotation=45, ha='right')
        ax.legend()
        ax.grid(True, alpha=0.3, axis='y')

        plt.tight_layout()
        return generate_plot_image(fig)

    except Exception as e:
        logger.error(f"Error generating campaign comparison chart: {e}")
        return None


def generate_platform_analysis_chart(df: pd.DataFrame) -> Optional[str]:
    """Generate platform-specific analysis chart"""
    if df.empty:
        return None

    try:
        # Get platform from account relationship
        posts_with_platform = Post.objects.select_related('account').filter(
            account__user=df.iloc[0]['account__user'] if 'account__user' in df.columns else None
        ).values('account__platform', 'likes', 'comments', 'shares', 'engagement')

        if not posts_with_platform:
            return None

        platform_df = pd.DataFrame(list(posts_with_platform))
        platform_stats = platform_df.groupby('account__platform').agg({
            'engagement': ['mean', 'count'],
        }).round(2)

        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6))

        # Platform engagement comparison
        platforms = platform_stats.index
        avg_engagement = platform_stats[('engagement', 'mean')]

        ax1.bar(platforms, avg_engagement, color=['#1DA1F2', '#4267B2', '#E1306C', '#0077B5'])
        ax1.set_title('Average Engagement by Platform', fontweight='bold')
        ax1.set_ylabel('Average Engagement')
        ax1.tick_params(axis='x', rotation=45)

        # Platform post distribution
        post_counts = platform_stats[('engagement', 'count')]
        ax2.pie(post_counts, labels=platforms, autopct='%1.1f%%', startangle=90)
        ax2.set_title('Post Distribution by Platform', fontweight='bold')

        plt.tight_layout()
        return generate_plot_image(fig)

    except Exception as e:
        logger.error(f"Error generating platform analysis chart: {e}")
        return None


def generate_legacy_chart(df: pd.DataFrame) -> Optional[str]:
    """Generate legacy engagement chart for compatibility"""
    if df.empty or len(df) < 2:
        return None

    try:
        plt.switch_backend('AGG')
        fig, ax = plt.subplots(figsize=(10, 6))

        df_sorted = df.sort_values("created_at")

        sns.lineplot(data=df_sorted, x="created_at", y="likes", label="Likes", ax=ax, linewidth=2)
        sns.lineplot(data=df_sorted, x="created_at", y="comments", label="Comments", ax=ax, linewidth=2)
        sns.lineplot(data=df_sorted, x="created_at", y="shares", label="Shares", ax=ax, linewidth=2)

        plt.xticks(rotation=45)
        ax.set_title("Engagement Metrics Over Time", fontsize=14, fontweight='bold')
        ax.legend()
        plt.grid(True, alpha=0.3)
        plt.tight_layout()

        return generate_plot_image(fig)

    except Exception as e:
        logger.error(f"Error generating legacy chart: {e}")
        return None


def generate_all_charts(df):
    """Generate all visualization charts including new types"""
    charts = {}

    try:
        # Basic charts
        charts["trend"] = generate_engagement_trend(df)
        charts["bar"] = generate_likes_comments_bar(df)
        charts["pie"] = generate_pie_chart(df)
        charts["legacy"] = generate_legacy_chart(df)

        # Advanced charts from requirements
        charts["heatmap"] = generate_engagement_heatmap(df)
        charts["histogram"] = generate_engagement_histogram(df)
        charts["growth_trend"] = generate_growth_trend_chart(df)
        charts["campaign_comparison"] = generate_campaign_comparison_chart(df)
        charts["platform_analysis"] = generate_platform_analysis_chart(df)

    except Exception as e:
        logger.error(f"Error generating charts: {e}")

    return charts


def generate_all_charts_cached(df, user_id: int = None):
    """Generate all visualization charts with caching"""
    if user_id:
        cache_params = {
            'data_hash': hashlib.md5(pd.util.hash_pandas_object(df).values.tobytes()).hexdigest(),
            'chart_types': ['trend', 'bar', 'pie', 'heatmap', 'histogram', 'growth_trend']
        }

        cached_charts = get_cached_analytics_result(user_id, 'dashboard_charts', cache_params)
        if cached_charts:
            return cached_charts

    charts = generate_all_charts(df)

    if user_id:
        cache_analytics_result(user_id, 'dashboard_charts', cache_params, charts, timeout=1800)

    return charts