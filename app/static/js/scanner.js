"use strict";
(function () {
    const create = (tag, text, className) => {
        const node = document.createElement(tag);
        if (text !== undefined && text !== null) node.textContent = String(text);
        if (className) node.className = className;
        return node;
    };
    function showStatus(node, message, error=false) {
        node.textContent = message;
        node.hidden = !message;
        node.classList.toggle("scan-error", error);
    }
    function sectionList(parent, heading, items) {
        if (!Array.isArray(items) || !items.length) return;
        parent.append(create("h3", heading, "result-section-title"));
        const list=create("ul",null,"result-list");
        items.forEach(item => list.append(create("li", item)));
        parent.append(list);
    }
    function displayResult(node, data) {
        node.replaceChildren();
        const severity = data.score === null ? "neutral" : data.score >= 70 ? "high" : data.score >= 30 ? "medium" : "low";
        node.className = "scan-result severity-"+severity;
        const head=create("div",null,"result-head");
        const summary=create("div");
        summary.append(create("p","HEURISTIC RISK RESULT","result-kicker"), create("h2",data.verdict,"result-verdict"),create("p","Evidence coverage: "+data.coverage,"result-coverage"));
        const score=create("div",null,"result-score");
        score.append(create("strong",data.score === null ? "—" : data.score),create("span","/100"));
        head.append(summary,score);
        const meter=create("progress",null,"risk-meter");
        meter.max=100; meter.value=data.score;meter.setAttribute("aria-label","Heuristic risk score "+data.score+" out of 100");
        node.append(head); if(data.score !== null) node.append(meter);
        node.append(create("h3","Warning signs","result-section-title"));
        if (data.signals.length) {
            const list=create("ul",null,"result-signals");
            data.signals.forEach(signal => {
                const li=create("li");
                li.append(create("strong",signal.title),create("p",signal.reason));list.append(li);
            });
            node.append(list);
        } else node.append(create("p","No strong patterns were matched. This does not establish safety.","result-muted"));
        sectionList(node,"Check observations",data.observations);
        if (data.details) {
            const rows=Object.entries(data.details).filter(([key,value]) => value && typeof value === "object" && "status" in value);
            if (rows.length) {
                node.append(create("h3","Technical checks","result-section-title"));
                const grid=create("div",null,"check-grid");
                rows.forEach(([key,value])=>{
                    const row=create("div",null,"check-item");
                    const label=({dns:"DNS",tls:"TLS certificate",rdap:"Registry age",mail_dns:"Mail DNS"})[key] || key;
                    row.append(create("strong",label),create("span",value.status.replaceAll("_"," "),"check-state"),create("p",value.message));
                    if(value.expires_on) row.append(create("small","Certificate expires: "+value.expires_on));
                    if(value.protocol) row.append(create("small",value.protocol));
                    if(Number.isInteger(value.age_days)) row.append(create("small","Registered: "+value.registered_on+" ("+value.age_days+" days ago)"));
                    grid.append(row);
                });
                node.append(grid);
            }
            if ("ocr_text" in data.details) {
                const d=create("details",null,"ocr-result");d.open=true;
                d.append(create("summary","Extracted text — check for errors"));
                d.append(create("p",data.details.ocr_text || "No readable text detected.","ocr-text"));
                d.append(create("small","OCR engine confidence indicator: "+data.details.ocr_confidence+"/100 (not fraud confidence)."));
                node.append(d);
            }
        }
        sectionList(node,"What you should do",data.actions);
        if (data.ai && data.ai.status !== "not_requested") {
            const ai=create("div",null,"ai-explanation");
            ai.append(create("h3",data.ai.status==="available"?"Optional AI explanation":"AI availability"),create("p",data.ai.message),create("small","The local heuristic score is unchanged."));
            node.append(ai);
        }
        node.append(create("p",data.disclaimer,"result-disclaimer"));
        node.hidden=false;
        node.focus({preventScroll:true});
        node.scrollIntoView({behavior:"smooth",block:"start"});
    }
    async function post(url, payload) {
        const abort=new AbortController();
        const timer=setTimeout(()=>abort.abort(),25000);
        try {
            const response=await fetch(url,{method:"POST",headers:{"Content-Type":"application/json","X-CYVORA-Scan":"1"},body:JSON.stringify(payload),signal:abort.signal,cache:"no-store"});
            let data;
            try {data=await response.json();} catch {throw new Error("Server returned an unexpected response. Try again.");}
            if (!response.ok) throw new Error(typeof data.detail==="string"?data.detail:"Analysis could not be completed.");
            if ((data.score !== null && !Number.isFinite(data.score))||!Array.isArray(data.signals)) throw new Error("Invalid analysis response.");
            return data;
        } catch(e) {
            if (e.name==="AbortError") throw new Error("The check is taking too long. Try again.");
            throw e;
        } finally {clearTimeout(timer);}
    }
    const form=document.querySelector("#scanner-form");
    if (form) {
        const modes={
            message:{label:"Message text",placeholder:"Paste a suspicious SMS, chat or email here…",help:"Checks for urgency, credential requests, unexpected rewards and other patterns.",max:4000},
            phone:{label:"Phone number",placeholder:"Example: +977 98XXXXXXXX",help:"Checks numbering format and optional context. No person or caller history is identified.",max:80},
            email:{label:"Email address",placeholder:"Example: sender@example.com",help:"Checks address syntax and domain mail DNS, not ownership or mailbox existence.",max:254},
            url:{label:"Website URL",placeholder:"Example: https://example.com",help:"Checks URL patterns without opening or following the link.",max:2048},
            image:{label:"Screenshot",placeholder:"",help:"Extracts English and Nepali screenshot text locally, then checks warning patterns.",max:0}
        };
        const tabs=Array.from(document.querySelectorAll(".tab[data-mode]")), input=document.querySelector("#scanner-input"), label=document.querySelector("#scanner-label"), help=document.querySelector("#scanner-help"), image=document.querySelector("#scanner-image"), file=document.querySelector("#screenshot-file"), context=document.querySelector("#scan-context"), extra=document.querySelector("#context-field"), submit=document.querySelector("#scanner-submit"), progress=document.querySelector("#scanner-progress"), result=document.querySelector("#scanner-result"), lang=document.querySelector("#ocr-language"), consent=document.querySelector("#use-ai");
        let mode="message", busy=false;
        function selectMode(next) {
            if(busy)return;
            mode=next;
            tabs.forEach(t=>{const selected=t.dataset.mode===next;t.classList.toggle("active",selected);t.setAttribute("aria-pressed",String(selected));});
            const conf=modes[next];
            label.textContent=conf.label; label.hidden=next==="image";
            input.hidden=next==="image";input.disabled=next==="image";input.placeholder=conf.placeholder;input.maxLength=conf.max||4000;input.value="";
            image.hidden=next!=="image";file.value="";
            help.textContent=conf.help;extra.hidden=next==="message";context.value="";
            result.hidden=true;result.replaceChildren();showStatus(progress,"");
            if(consent)consent.checked=false;
        }
        tabs.forEach(t=>t.addEventListener("click",()=>selectMode(t.dataset.mode)));
        const readImage=(file)=>new Promise((resolve,reject)=>{
            const reader=new FileReader();
            reader.onload=()=>resolve(String(reader.result).split(",")[1]);
            reader.onerror=()=>reject(new Error("Unable to read the screenshot."));
            reader.readAsDataURL(file);
        });
        form.addEventListener("submit",async e=>{
            e.preventDefault();
            if(busy)return;
            let payload={context:mode==="message"?"":context.value.trim(),use_ai:!!consent?.checked};
            try {
                busy=true;submit.disabled=true;tabs.forEach(t=>t.disabled=true);result.hidden=true;result.replaceChildren();
                showStatus(progress,mode==="image"?"Extracting text and analyzing warning signs…":"Analyzing warning signals…");
                if(mode==="image"){
                    const selected=file.files[0];
                    if(!selected)throw new Error("Select a PNG or JPEG screenshot.");
                    if(selected.size>5*1024*1024)throw new Error("Choose an image smaller than 5 MB.");
                    payload.image_base64=await readImage(selected);payload.language=lang.value;
                } else {
                    payload.value=input.value.trim();
                    if(!payload.value)throw new Error("Enter "+modes[mode].label.toLowerCase()+".");
                }
                const data=await post("/api/scan/"+mode,payload);
                showStatus(progress,"");displayResult(result,data);
            } catch(err){showStatus(progress,err.message||"Unable to analyze. Please try again.",true);}
            finally {busy=false;submit.disabled=false;tabs.forEach(t=>t.disabled=false);}
        });
    }
    const website=document.querySelector("#website-form");
    if(website){
        const input=document.querySelector("#website-input"), submit=document.querySelector("#website-submit"), progress=document.querySelector("#website-progress"), result=document.querySelector("#website-result");
        website.addEventListener("submit",async e=>{
            e.preventDefault();
            if(submit.disabled)return;
            submit.disabled=true;result.hidden=true;result.replaceChildren();
            showStatus(progress,"Checking public DNS, TLS and registry data…");
            try{
                const value=input.value.trim();if(!value)throw new Error("Enter a website address.");
                const data=await post("/api/website/check",{value});
                showStatus(progress,"");displayResult(result,data);
            }catch(err){showStatus(progress,err.message||"Website check unavailable.",true);}
            finally{submit.disabled=false;}
        });
    }
})();
