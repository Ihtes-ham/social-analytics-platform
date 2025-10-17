import os
import logging

logger = logging.getLogger(__name__)


def generate_caption(text):
    """
    Generate an enhanced social media caption using OpenAI API.
    Falls back to simple rule-based caption if OpenAI is not available.

    Args:
        text (str): The original content to generate caption for

    Returns:
        str: Enhanced caption text
    """
    OPENAI_KEY = os.getenv("OPENAI_API_KEY")

    # Fallback if no API key
    if not OPENAI_KEY:
        logger.info("OpenAI API key not found, using fallback caption")
        return generate_fallback_caption(text)

    try:
        import openai
        openai.api_key = OPENAI_KEY

        # More specific prompt for better results
        prompt = f"""Create an engaging social media caption based on the following content. 
        Make it catchy, professional, and suitable for multiple platforms.
        Keep it under 30 words and add relevant hashtags.

        Original content: {text}

        Enhanced caption:"""

        response = openai.Completion.create(
            model="text-davinci-003",
            prompt=prompt,
            max_tokens=100,
            temperature=0.7,
            n=1,
            stop=None
        )

        caption = response.choices[0].text.strip()

        # Validate and clean the response
        if caption and len(caption) > 0:
            logger.info("Successfully generated AI caption")
            return caption
        else:
            logger.warning("OpenAI returned empty caption, using fallback")
            return generate_fallback_caption(text)

    except ImportError:
        logger.error("OpenAI package not installed")
        return generate_fallback_caption(text)

    except Exception as e:
        logger.error(f"OpenAI API error: {e}")
        return generate_fallback_caption(text)


def generate_fallback_caption(text):
    """
    Generate a simple rule-based caption when AI is not available.

    Args:
        text (str): Original content

    Returns:
        str: Fallback caption
    """
    # Extract first sentence or truncate
    if len(text) > 150:
        caption = text[:147] + "..."
    else:
        caption = text

    # Add basic hashtags based on content length
    if len(text) > 50:
        caption += "\n\n#socialmedia #post"
    else:
        caption += " #update"

    return caption


def generate_ai_insight(stats_data):
    """
    Generate AI-powered insights from social media statistics.

    Args:
        stats_data (dict): Dictionary containing engagement statistics

    Returns:
        str: AI-generated insights text
    """
    OPENAI_KEY = os.getenv("OPENAI_API_KEY")

    if not OPENAI_KEY:
        return generate_fallback_insight(stats_data)

    try:
        import openai
        openai.api_key = OPENAI_KEY

        prompt = f"""
        Analyze these social media engagement statistics and provide 2-3 concise insights and recommendations:

        Total Posts: {stats_data.get('total_posts', 0)}
        Total Likes: {stats_data.get('total_likes', 0)}
        Total Comments: {stats_data.get('total_comments', 0)}
        Total Shares: {stats_data.get('total_shares', 0)}
        Total Engagement: {stats_data.get('total_engagement', 0)}

        Provide brief, actionable insights in a friendly tone:
        """

        response = openai.Completion.create(
            model="text-davinci-003",
            prompt=prompt,
            max_tokens=150,
            temperature=0.7,
            n=1
        )

        insight = response.choices[0].text.strip()
        return insight if insight else generate_fallback_insight(stats_data)

    except Exception as e:
        logger.error(f"AI insight generation error: {e}")
        return generate_fallback_insight(stats_data)


def generate_fallback_insight(stats_data):
    """
    Generate basic insights when AI is not available.

    Args:
        stats_data (dict): Engagement statistics

    Returns:
        str: Basic insights text
    """
    total_posts = stats_data.get('total_posts', 0)
    total_engagement = stats_data.get('total_engagement', 0)

    if total_posts == 0:
        return "Start posting content to see engagement insights!"

    avg_engagement = total_engagement / total_posts

    if avg_engagement > 100:
        return "Great engagement! Your content is resonating well with your audience. Keep up the good work!"
    elif avg_engagement > 50:
        return "Good engagement levels. Try experimenting with different content types to boost interaction."
    else:
        return "Consider optimizing your posting times and content strategy to improve engagement."