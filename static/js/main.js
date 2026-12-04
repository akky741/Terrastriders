function filterCards() {
 const q=(document.getElementById('stateSearch')?.value||'').toLowerCase();
 document.querySelectorAll('.destination-item').forEach(el=>el.style.display=el.dataset.search.includes(q)?'':'none');
}
