/**
 * draw.io as the SQA Paper Tool embeds it (docs/develop/drawio.md): replaces the release's
 * js/PostConfig.js (infra/drawio/fetch.sh). Runs after draw.io's own initialisation.
 */
window.ICONSEARCH_PATH = null;
window.ICON_SERVICE_PATH = null;

/**
 * Labels as SVG text in exports: draw.io draws HTML labels (the default) as <foreignObject>,
 * which no PDF converter reads; our PDF export turns the SVG into PDF in the browser
 * (frontend/src/lib/diagrams/svgToPdf.ts). While an SVG is made, every label that draw.io can
 * convert (its own per-cell "convertToSvg" path: text, bold, italic, line breaks, alignment)
 * becomes <text>; what it cannot convert stays a foreignObject with its plain-text fallback.
 * The editor's own canvas is not affected: on screen labels are HTML elements, not this canvas.
 */
(function()
{
	var exporting = 0;
	var getSvg = Graph.prototype.getSvg;
	var configureCanvas = mxText.prototype.configureCanvas;

	Graph.prototype.getSvg = function()
	{
		exporting++;

		try
		{
			return getSvg.apply(this, arguments);
		}
		finally
		{
			exporting--;
		}
	};

	mxText.prototype.configureCanvas = function(c)
	{
		configureCanvas.apply(this, arguments);

		if (exporting > 0)
		{
			c.allowConvertHtmlToSvg = true;
		}
	};
})();
