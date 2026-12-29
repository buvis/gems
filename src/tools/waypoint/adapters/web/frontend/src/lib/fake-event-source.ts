// For tests only: an EventSource that the test opens, fails and feeds. jsdom has none.
type Handler = ((event: Event) => void) | null;

export class FakeEventSource extends EventTarget {
	static readonly CONNECTING = 0;
	static readonly OPEN = 1;
	static readonly CLOSED = 2;

	/** All instances since the last reset, the oldest first. */
	static instances: FakeEventSource[] = [];

	static reset(): void {
		FakeEventSource.instances = [];
	}

	/** The instances that nobody has closed. */
	static live(): FakeEventSource[] {
		return FakeEventSource.instances.filter((one) => one.readyState !== FakeEventSource.CLOSED);
	}

	readonly url: string;
	readyState: number = FakeEventSource.CONNECTING;
	onopen: Handler = null;
	onerror: Handler = null;
	onmessage: Handler = null;

	constructor(url: string | URL) {
		super();
		this.url = String(url);
		FakeEventSource.instances.push(this);
	}

	close(): void {
		this.readyState = FakeEventSource.CLOSED;
	}

	/** The server has accepted the stream. */
	open(): void {
		if (this.readyState === FakeEventSource.CLOSED) return;
		this.readyState = FakeEventSource.OPEN;
		this.give(new Event('open'), this.onopen);
	}

	/** The stream is lost. As in a browser, it stays alive for its own retry until close(). */
	fail(): void {
		if (this.readyState === FakeEventSource.CLOSED) return;
		this.readyState = FakeEventSource.CONNECTING;
		this.give(new Event('error'), this.onerror);
	}

	/** The server answers with an HTTP error. As in a browser, there is no retry after it. */
	refuse(): void {
		if (this.readyState === FakeEventSource.CLOSED) return;
		this.readyState = FakeEventSource.CLOSED;
		this.give(new Event('error'), this.onerror);
	}

	/** An event of the server with a name and its data as text. */
	send(name: string, data: string): void {
		if (this.readyState !== FakeEventSource.OPEN) return;
		this.give(new MessageEvent(name, { data }), name === 'message' ? this.onmessage : null);
	}

	/** The event "change" with its topics, with the spaces that the server writes. */
	change(...topics: string[]): void {
		const list = topics.map((topic) => JSON.stringify(topic)).join(', ');
		this.send('change', `{"topics": [${list}]}`);
	}

	private give(event: Event, handler: Handler): void {
		this.dispatchEvent(event);
		handler?.call(this, event);
	}
}
