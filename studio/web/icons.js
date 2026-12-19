// A small local outline icon set, all drawn on a 24-unit grid.
const paths = {
 punch:"M4 4h3v16H4M20 4h-3v16h3M2 10v4m8-5v6m4-8v10m8-7v4",
 design:"M3 11v3m4-8v13m4-10v8m4-4v2m4-13 1.4 4.6L24 8l-3.6 1.4L19 14l-1.4-4.6L14 8l3.6-1.4Z",
 heart:"M12 21 3.6 12.4C-1 7 5 0 10 4.6l2 1.9 2-1.9C19 0 25 7 20.4 12.4L12 21Z",
 metro:"M2 21h20l-6-18H9L2 21zM10 17 20 4M5 16h14M10 7h2",
 drag:"M3 3l7 18 2-8 8-3zM14 14l7 7",
 mix:"M3 4h7v16H3zM14 4h7v7h-7zM14 15h7v5h-7z",
 layers:"M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5",
 settings:"M9 4l1-2h4l1 2 2 1 2-.2 2.2 3.5-1.4 2v3.4l1.4 2-2.2 3.5-2-.2-2 1-1 2h-4l-1-2-2-1-2 .2-2.2-3.5 1.4-2v-3.4l-1.4-2L5 4.8 7 5zM15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0",
 file:"M6 2.5h8L20 8v12q0 1.5-1.5 1.5H6q-2 0-2-2v-15q0-2 2-2zM14 3v5h5M8 12h8M8 16h6",
 upload:"M12 15V3M7 8l5-5 5 5M4 14v5q0 2 2 2h12q2 0 2-2v-5",
 download:"M12 3v12m-5-5 5 5 5-5M4 15v4q0 2 2 2h12q2 0 2-2v-4",
 more:"M5 12h.1M12 12h.1M19 12h.1",
 globe:"M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M2 12h20M12 2q-8 10 0 20 8-10 0-20",
 wave:"M2 10v4m4-8v12m4-15v18m4-14v10m4-12v14m4-9v4",
 down:"M6 9l6 6 6-6", right:"M9 6l6 6-6 6",
 play:"M7 4.7Q7 3 8.6 4L21 11q1.5 1 0 2L8.6 20Q7 21 7 19.3Z",
 pause:"M6 4h4v16H6zM14 4h4v16h-4z", start:"M5 4v16h2V4zM19 4L8 12l11 8z",
 loop:"M3 11V9q0-4 4-4h13l-3-3m3 3-3 3m4 5v2q0 4-4 4H4l3-3m-3 3 3 3",
 volume:"M2.5 9H7l5-4v14l-5-4H2.5zM16 8q4 4 0 8m3-11q7 7 0 14",
 mute:"M2.5 9H7l5-4v14l-5-4H2.5zM16 9l6 6m0-6-6 6",
 history:"M3 11a9 9 0 1 1 1 6M3 5v6h6m3-4v5l3 2",
 mic:"M8 6a4 4 0 0 1 8 0v6a4 4 0 0 1-8 0zM4 11a8 8 0 0 0 16 0M12 19v3",
 chip:"M5 5h14v14H5zM9 9h6v6H9zM9 2v3m6-3v3m6 4h-2m2 6h-2M9 19v3m6-3v3M5 9H2m3 6H2",
 user:"M8 7a4 4 0 1 1 8 0 4 4 0 0 1-8 0M4 21v-2q0-5 8-5t8 5v2",
 audio:"M3 10v4m4.5-8v12M12 3v18m4.5-13v8M21 10v4",
 sliders:"M3 7h4m4 0h10M7 7a2.2 2.2 0 1 1 4.4 0A2.2 2.2 0 1 1 7 7M3 17h10m4 0h4m-8 0a2.2 2.2 0 1 1 4.4 0 2.2 2.2 0 1 1-4.4 0",
 reset:"M3 5v6h6M3.5 11a8.6 8.6 0 1 1 1.3 6",
 tune:"M3 6h10m4 0h4M3 12h4m4 0h10M3 18h10m4 0h4M14 4v4h3V4zM7 10v4h3v-4zM14 16v4h3v-4z",
 search:"M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0M16 16l5 5",
 close:"M6 6l12 12M18 6L6 18", check:"M4 13l5 5L20 6",
 folder:"M2 6q0-2 2-2h5l3 3h8q2 0 2 2v9q0 2-2 2H4q-2 0-2-2z",
 copy:"M9 9h12v12H9zM15 6V3H3v12h3",
 trash:"M3 6h18M5 6l1 15h12l1-15M9 6V3h6v3m-5 4v7m4-7v7",
 arrow:"M4 12h16m-6-6 6 6-6 6",
};
function icon(name){
  const filled=['play','pause','start'].includes(name);
  return '<svg aria-hidden="true" viewBox="0 0 24 24" stroke="currentColor" fill="'+(filled?'currentColor':'none')+'" stroke-width="'+(filled?0:name==='more'?3.7:1.8)+'" stroke-linecap="round" stroke-linejoin="round"><path d="'+paths[name]+'"/></svg>';
}
document.querySelectorAll('[data-i]').forEach(el=>el.outerHTML=icon(el.dataset.i));
