(() => {
"use strict";
const out=document.getElementById("view"),status=document.getElementById("snapshot");
const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const f=(v,n=2)=>Number.isFinite(v)?v.toLocaleString("fr-FR",{minimumFractionDigits:n,maximumFractionDigits:n}):"—";
const m=v=>Number.isFinite(v)?f(v)+" €":"—";const date=s=>/^\d{4}-\d{2}-\d{2}$/.test(s)?s.split("-").reverse().join("/"):"—";
const href=s=>typeof s==="string"&&/^https:\/\/(?:ch\.|www\.)?zonebourse\.com\//.test(s)?'<a href="'+esc(s)+'">Source Zonebourse</a>':"";
const tbl=(heads,rows)=>'<div class="scroll"><table><thead><tr>'+heads.map(h=>'<th scope="col">'+h+'</th>').join("")+'</tr></thead><tbody>'+rows.join("")+'</tbody></table></div>';
const row=(cells,stale=false)=>'<tr'+(stale?' data-stale':'')+'><th scope="row">'+cells[0]+'</th>'+cells.slice(1).map(x=>'<td>'+x+'</td>').join("")+'</tr>';
const card=(label,value)=>'<div><span>'+label+'</span><strong>'+value+'</strong></div>';
async function render(){
 const response=await fetch("APPLICATION/jumeau-data.json",{cache:"no-store"});
 if(!response.ok)throw Error("bad response");
 const d=await response.json();
 if(d.version!==1||date(d.seance)==="—"||!Array.isArray(d.positions)||!Array.isArray(d.revues)||!Array.isArray(d.journal)||!Array.isArray(d.historique)||!Number.isFinite(d.solde_eur)||!Number.isFinite(d.liquidites_eur)) throw Error("bad snapshot");
 const message=d.provisoire?'<p class="notice"><b>Valorisation provisoire.</b> '+esc(d.valides)+'/40 valeurs contrôlées. Les cours reportés ne peuvent pas déclencher d’arbitrage. Pas de performance certifiée pour cette séance.</p>':'';
 const cards='<div class="cards">'+card(d.provisoire?"Solde provisoire":"Solde net",m(d.solde_eur))+card("Liquidités",m(d.liquidites_eur))+card("B · référence",m(d.reference_eur))+card("Frais cumulés",m(d.frais_cumules_eur))+'</div>';
 const sum='<p>'+esc(d.positions.length)+' lignes · '+f(d.frais_vente_pct,1)+' % à la vente, '+f(d.frais_achat_pct,1)+' % à l’achat. L’écart achat-vente simulé est suivi séparément : '+m(d.spread_cumule_eur)+'.</p><p>Base 100 : <b>'+f(d.base100)+'</b> · B : <b>'+f(d.reference_base100)+'</b> · Repli maximal : <b>'+(!Number.isFinite(d.repli_pct)?"—":f(d.repli_pct)+" %")+'</b>. Départ validé : '+date(d.demarrage_valide)+'.</p>';
 const reviews='<h2>Décisions</h2>'+[...d.revues].reverse().map(r=>'<p><b>'+date(r.seance)+' · '+esc(r.statut)+(r.paire?' · '+esc(r.paire.join(' → ')):'')+'</b><br>'+esc(r.note)+' '+href(r.source)+'</p>').join("");
 const holdings='<h2>Positions</h2>'+tbl(["Valeur","Titres","Valeur","Cours au"],d.positions.map(p=>row([esc(p.societe)+'<small>'+esc(p.ticker)+'</small>',f(p.quantite,4),m(p.valeur_eur),date(p.date_cours)+(p.actuel?'':' · report')],!p.actuel)));
 const journal='<h2>Journal indépendant</h2>'+(d.journal.length?tbl(["Séance","Vente → achat","Frais","Spread estimé"],[...d.journal].reverse().map(t=>row([date(t.seance),esc(t.vente+' → '+t.achat),m(t.frais_eur),m(t.spread_eur)]))):'<p>Aucun arbitrage exécuté.</p>');
 const history='<h2>Historique</h2>'+tbl(["Séance","Jumeau (base 100)","B (base 100)"],[...d.historique].reverse().map(t=>row([date(t.seance)+(t.provisoire?' · provisoire':''),f(t.base100),f(t.reference_base100)],t.provisoire)));
 out.innerHTML=message+cards+sum+reviews+holdings+journal+history;
 status.textContent="Clôture du "+date(d.seance)+" · "+d.source;
}
render().catch(()=>{status.textContent="Instantané de secours du 18/12/2026 : dernière mise à jour non chargée.";});
})();
