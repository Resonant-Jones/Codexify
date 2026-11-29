package ai.resonantconstructs.codexify.scout.ui

import ai.resonantconstructs.codexify.scout.R
import ai.resonantconstructs.codexify.scout.conversation.ScoutThreadSource
import androidx.annotation.DrawableRes
import androidx.compose.foundation.Image
import androidx.compose.material3.LocalContentColor
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.ColorFilter
import androidx.compose.ui.res.painterResource
import androidx.compose.foundation.layout.size
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp

/** A thread's canonical origin, never its completion model or provider. */
internal fun scoutSourceForOrigin(originSystem: String?): ScoutThreadSource? =
    ScoutThreadSource.entries.firstOrNull { it.origin != null && it.origin == originSystem }

@DrawableRes
private fun scoutOriginLogoResource(source: ScoutThreadSource): Int? = when (source) {
    ScoutThreadSource.All -> null
    ScoutThreadSource.Codexify -> R.drawable.scout_origin_codexify
    ScoutThreadSource.OpenAI -> R.drawable.scout_origin_openai
    ScoutThreadSource.Anthropic -> R.drawable.scout_origin_anthropic
}

@Composable
internal fun ScoutOriginLogo(
    source: ScoutThreadSource,
    modifier: Modifier = Modifier,
    size: Dp = 18.dp,
    contentDescription: String? = null,
) {
    val drawable = scoutOriginLogoResource(source) ?: return
    Image(
        painter = painterResource(drawable),
        contentDescription = contentDescription,
        modifier = modifier.size(size),
        // The OpenAI/Anthropic marks are monochrome; Codexify has its own filled badge.
        colorFilter = if (source == ScoutThreadSource.Codexify) null else ColorFilter.tint(LocalContentColor.current),
    )
}
