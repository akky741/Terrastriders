(() => {
  const form = document.getElementById('terra-music-search');
  const input = document.getElementById('terra-music-query');
  const output = document.getElementById('terra-music-results');
  if (!form || !input || !output) return;
  const make = (tag, cls, text) => { const el = document.createElement(tag); if (cls) el.className = cls; if (text !== undefined) el.textContent = text; return el; };
  function render(items) {
    output.replaceChildren();
    if (!items.length) { output.append(make('p','music-empty','No matching tracks found. Try another artist, song or mood.')); return; }
    items.slice(0,5).forEach((track, index) => {
      const row = make('article','music-track-row');
      const art = make('img','music-track-art'); art.src = track.artworkUrl100 || ''; art.alt = ''; art.loading = 'lazy';
      const number = make('span','music-track-number',String(index+1).padStart(2,'0'));
      const details = make('div','music-track-details');
      details.append(make('strong','',track.trackName || 'Untitled track'), make('small','',track.artistName || 'Unknown artist'));
      const actions = make('div','music-track-actions');
      if (track.previewUrl) { const audio = make('audio','music-preview'); audio.controls = true; audio.preload = 'none'; audio.src = track.previewUrl; audio.setAttribute('aria-label','Preview '+(track.trackName || 'track')); actions.append(audio); }
      if (track.trackViewUrl) { const link = make('a','music-open-link','Open track →'); link.href = track.trackViewUrl; link.target = '_blank'; link.rel = 'noopener noreferrer'; actions.append(link); }
      row.append(number, art, details, actions); output.append(row);
    });
  }
  async function search(query) {
    output.replaceChildren(make('p','music-loading','Searching music catalogue…'));
    try {
      const url = new URL('https://itunes.apple.com/search');
      url.search = new URLSearchParams({term:query,entity:'song',limit:'5',country:'IN'}).toString();
      const response = await fetch(url.toString(), {headers:{'Accept':'application/json'}});
      if (!response.ok) throw new Error('Music search unavailable');
      const data = await response.json();
      render(Array.isArray(data.results) ? data.results : []);
    } catch (_) {
      output.replaceChildren(make('p','music-empty','Music search is temporarily unavailable. You can search on YouTube Music instead.'));
      const link = make('a','music-fallback-link','Open YouTube Music search →');
      link.href = 'https://music.youtube.com/search?q=' + encodeURIComponent(query); link.target='_blank'; link.rel='noopener noreferrer'; output.append(link);
    }
  }
  form.addEventListener('submit', event => { event.preventDefault(); const q=input.value.trim(); if(q) search(q); });
  search(input.value.trim() || 'trending Indian travel songs');
})();
