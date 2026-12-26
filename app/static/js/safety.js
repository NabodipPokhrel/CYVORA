"use strict";
document.addEventListener("DOMContentLoaded", () => {
  const guide=document.querySelector("[data-guide]");
  if (guide) {
    const checks=[...guide.querySelectorAll("[data-guide-check]")];
    const update=()=>{guide.querySelector("[data-guide-progress]").textContent=checks.filter(c=>c.checked).length+" / "+checks.length+" steps";};
    checks.forEach(c=>c.addEventListener("change",update));update();
  }
  async function send(form,payload) {
    const response=await fetch(form.getAttribute("action"),{method:"POST",credentials:"same-origin",
      headers:{"Content-Type":"application/json","X-CYVORA-CSRF":form.elements.csrf_token.value},
      body:JSON.stringify(payload)});
    const data=await response.json().catch(()=>({}));
    if(!response.ok||!data.ok)throw new Error(typeof data.detail==="string"?data.detail:"Request failed. Refresh and try again.");
    return data;
  }
  const reveal=document.querySelector("[data-invite-result]");
  const accept=document.querySelector('[data-safety-special="accept"]');
  const preview=document.querySelector('[data-safety-special="preview"]');
  if(preview&&accept)preview.elements.code.addEventListener("input",()=>{accept.hidden=true;accept.elements.code.value="";accept.elements.confirmed.checked=false;});
  for (const form of document.querySelectorAll("[data-safety-special]")) {
    form.addEventListener("submit",async event=>{
      event.preventDefault();
      if(form.dataset.busy==="1")return;
      const button=form.querySelector("button[type=submit]");
      const feedback=form.querySelector(".trust-feedback");
      button.disabled=true;form.dataset.busy="1";feedback.hidden=false;feedback.classList.remove("trust-error");feedback.textContent="Working…";
      try {
        if(form.dataset.safetySpecial==="invite"){
          const data=await send(form,{kind:form.elements.kind.value,confirmed:form.elements.confirmed.checked});
          reveal.querySelector("[data-invite-code]").value=data.code;
          reveal.hidden=false;
          feedback.textContent="Invitation created. Copy the code before leaving this page.";
          return;
        } else if(form.dataset.safetySpecial==="preview"){
          accept.hidden=true;
          const code=form.elements.code.value.trim();
          const data=await send(form,{code});
          if(form.elements.code.value.trim()!==code)throw new Error("Code changed. Check the invitation again.");
          accept.elements.code.value=code;
          accept.elements.confirmed.checked=false;
          accept.querySelector("[data-inviter]").textContent="Inviting account: "+data.name;
          accept.querySelector("[data-invite-kind]").textContent=data.kind==="family"?"Family safety connection":"Trusted contact connection";
          accept.hidden=false;feedback.textContent="Review the account name and consent below.";
        } else {
          const code=form.elements.code.value;
          const data=await send(form,{code,confirmed:form.elements.confirmed.checked});
          if(data.ok){feedback.textContent="Connected. Refreshing…";window.location.reload();return;}
        }
      }catch(err){feedback.classList.add("trust-error");feedback.textContent=err.message||"Could not connect.";}
      button.disabled=false;form.dataset.busy="0";
    });
  }
  const copy=document.querySelector("[data-copy-code]");
  if(copy)copy.addEventListener("click",async()=>{
    const input=reveal.querySelector("[data-invite-code]");
    const status=reveal.querySelector("[data-copy-feedback]");
    try{await navigator.clipboard.writeText(input.value);status.textContent="Copied. Share privately.";}
    catch{input.select();status.textContent="Select and copy the code manually (Ctrl+C).";}
  });
  for(const form of document.querySelectorAll("[data-safety-disconnect]")){
    form.addEventListener("submit",event=>{
      if(!window.confirm("Disconnect this invitation or contact? Shared alert history will be removed.")){
        event.preventDefault();event.stopImmediatePropagation();
      }
    },true);
  }
  const quiz=document.querySelector("[data-awareness-form]");
  if(quiz){
    const cards=[...quiz.querySelectorAll("[data-scenario]")];
    const summary=quiz.querySelector("[data-quiz-summary]");
    const error=quiz.querySelector("[data-quiz-error]");
    const button=quiz.querySelector("button[type=submit]");
    const progress=quiz.querySelector("[data-quiz-progress]");
    const update=()=>{progress.textContent=cards.filter(c=>c.querySelector("input:checked")).length+" of "+cards.length+" answered";};
    quiz.addEventListener("change",update);update();
    quiz.addEventListener("submit",async(event)=>{
      event.preventDefault();
      if(quiz.dataset.busy==="1")return;
      quiz.dataset.busy="1";button.disabled=true;error.hidden=true;
      const answers={};
      for(const card of cards){
        const picked=card.querySelector("input:checked");
        if(picked)answers[card.dataset.scenario]=Number(picked.value);
      }
      try{
        const response=await fetch(quiz.getAttribute("action"),{method:"POST",headers:{"Content-Type":"application/json","X-CYVORA-Quiz":"1"},body:JSON.stringify({answers})});
        const data=await response.json().catch(()=>({}));
        if(!response.ok||!Array.isArray(data.results))throw new Error(typeof data.detail==="string"?data.detail:"Quiz could not be graded.");
        for(const result of data.results){
          const card=cards.find(c=>c.dataset.scenario===result.id);
          if(!card)continue;
          const feedback=card.querySelector("[data-feedback]");
          feedback.hidden=false;
          feedback.classList.toggle("quiz-correct",result.correct);
          feedback.classList.toggle("quiz-incorrect",!result.correct);
          feedback.textContent=(result.correct?"Correct — ":"Safer choice: "+result.correct_choice+". ")+result.explanation;
        }
        summary.hidden=false;
        summary.querySelector("[data-quiz-score]").textContent=data.score+" / "+data.total+" correct";
        summary.querySelector("[data-quiz-message]").textContent=data.score===data.total?"Excellent practice. Keep verifying real-world requests independently.":"Review the explanations above, then try again. Practice is not a guarantee against scams.";
        summary.scrollIntoView({block:"center"});
      }catch(err){error.hidden=false;error.classList.add("trust-error");error.textContent=err.message||"Could not connect.";}
      quiz.dataset.busy="0";button.disabled=false;
    });
    quiz.addEventListener("reset",()=>{
      summary.hidden=true;error.hidden=true;
      cards.forEach(c=>{c.querySelector("[data-feedback]").hidden=true;});
      setTimeout(update,0);
    });
  }
});
