// Text of an agent as HTML. This is the only text that goes through `{@html ...}`.
import MarkdownIt from 'markdown-it';

const WEB_ADDRESS = /^https?:\/\//i;

const md = new MarkdownIt({ html: false, linkify: false, breaks: true });
const { escapeHtml } = md.utils;

// Accept each address here: the rules below are the one gate. They also see the
// empty address, for which markdown-it does not ask.
md.validateLink = () => true;

/** The end of each open link of this call, the innermost link last. */
function linkEnds(env?: Record<string, unknown>) {
	return env?.linkEnds as string[];
}

/**
 * An address as text: markdown-it encodes each letter that is not ASCII, and the
 * person must read it. Encoded ASCII such as `%3C` stays encoded.
 */
function readable(address: string) {
	return address.replace(/(?:%[89a-f][0-9a-f])+/gi, (bytes) => {
		try {
			return decodeURIComponent(bytes);
		} catch {
			// These bytes are no valid text.
			return bytes;
		}
	});
}

md.renderer.rules.link_open = (tokens, index, options, env, self) => {
	const token = tokens[index];
	const address = String(token.attrGet('href') ?? '');
	if (WEB_ADDRESS.test(address)) {
		token.attrSet('target', '_blank');
		token.attrSet('rel', 'noopener noreferrer');
		linkEnds(env).push('</a>');
		return self.renderToken(tokens, index, options);
	}
	// A refused link is shown as its Markdown, so that the person can read it.
	const isAuto = token.info === 'auto';
	linkEnds(env).push(isAuto ? '&gt;' : `](${escapeHtml(readable(address))})`);
	return isAuto ? '&lt;' : '[';
};

md.renderer.rules.link_close = (_tokens, _index, _options, env) => linkEnds(env).pop() ?? '';

// An image is its description or its address: an `<img>` is never made.
md.renderer.rules.image = (tokens, index, options, env, self) => {
	const token = tokens[index];
	const description = self.renderInlineAsText(token.children ?? [], options, env);
	return escapeHtml(description || readable(String(token.attrGet('src') ?? '')));
};

/** Markdown as HTML that is safe to put into the page. */
export function renderMarkdown(text: string): string {
	return md.render(text, { linkEnds: [] });
}
