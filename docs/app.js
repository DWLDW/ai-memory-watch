(function(){var t=document.createElement('div');t.id='tip';document.body.appendChild(t);
function show(e){var el=e.target.closest('.mark');if(!el)return;t.textContent=el.getAttribute('data-tip');t.style.display='block';mv(e,el)}
function mv(e,el){var x=e.clientX,y=e.clientY;if(!x&&el){var b=el.getBoundingClientRect();x=b.left+b.width/2;y=b.top}
var w=t.offsetWidth;t.style.left=Math.max(6,Math.min(innerWidth-w-6,x+12))+'px';t.style.top=Math.max(6,y-t.offsetHeight-12)+'px'}
function hide(){t.style.display='none'}
document.addEventListener('mouseover',show);document.addEventListener('mousemove',function(e){if(t.style.display==='block')mv(e,e.target.closest('.mark'))});
document.addEventListener('mouseout',function(e){if(e.target.closest('.mark'))hide()});
document.addEventListener('focusin',show);document.addEventListener('focusout',hide);
document.addEventListener('touchstart',function(e){var el=e.target.closest&&e.target.closest('.mark');if(el){t.textContent=el.getAttribute('data-tip');t.style.display='block';var b=el.getBoundingClientRect();t.style.left=Math.max(6,Math.min(innerWidth-t.offsetWidth-6,b.left))+'px';t.style.top=Math.max(6,b.top-t.offsetHeight-8)+'px'}else hide()},{passive:true});
window.addEventListener('beforeprint',function(){document.querySelectorAll('details.srcall').forEach(function(d){d.setAttribute('data-was',d.open?'1':'0');d.open=true})});
window.addEventListener('afterprint',function(){document.querySelectorAll('details.srcall').forEach(function(d){d.open=d.getAttribute('data-was')==='1'})});
})();
