from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
import json

from app.dependencies import get_auth
from app.security import rate_limiter
from app.services import risk_engine, network_checks, ocr_service, ai_service
from app.views import render

router = APIRouter()


class ScanInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: str = Field(min_length=1,max_length=4000)
    context: str = Field(default="",max_length=4000)
    use_ai: bool = False


class ImageInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    image_base64: str = Field(min_length=1,max_length=((5*1024*1024+2)//3)*4)
    context: str = Field(default="",max_length=4000)
    language: str = "eng+nep"
    use_ai: bool = False


def api_docs(model):
    return {
        "parameters": [{"name":"X-CYVORA-Scan","in":"header","required":True,"schema":{"type":"string","default":"1"},"description":"Use the value 1 for API requests."}],
        "requestBody":{"required":True,"content":{"application/json":{"schema":model.model_json_schema()}}}
    }


async def read_json(request: Request, limit: int):
    # A browser cross-origin request cannot set this custom header without
    # preflight; CYVORA does not enable CORS. Prevent cross-site scan requests.
    if request.headers.get("X-CYVORA-Scan") != "1":
        raise HTTPException(403,"Scanner request header is missing.")
    if request.headers.get("content-type","").split(";",1)[0].strip().lower()!="application/json":
        raise HTTPException(415,"Use JSON.")
    rate_limiter.check(request,"scan",20)
    if request.headers.get("Content-Length"):
        try:
            if int(request.headers["Content-Length"])>limit:
                raise HTTPException(413,"Input too large.")
        except ValueError:
            raise HTTPException(400,"Invalid content length.") from None
    raw=bytearray()
    async for chunk in request.stream():
        if len(raw)+len(chunk)>limit:
            raise HTTPException(413,"Input too large.")
        raw.extend(chunk)
    try:
        return json.loads(raw)
    except (ValueError,UnicodeError,RecursionError):
        raise HTTPException(400,"Invalid JSON.") from None


async def text_input(request: Request) -> ScanInput:
    data=await read_json(request,48*1024)
    try:
        parsed=ScanInput.model_validate(data)
        if not parsed.value.strip():
            raise ValueError()
        return parsed
    except (ValidationError,ValueError):
        raise HTTPException(400,"Provide a non-empty input within the permitted length.") from None


async def image_input(request: Request) -> ImageInput:
    data=await read_json(request,8*1024*1024)
    try:
        return ImageInput.model_validate(data)
    except ValidationError:
        raise HTTPException(400,"Provide a PNG or JPEG screenshot within the permitted size.") from None


def with_ai(report, requested, excerpt=""):
    report["ai"]=ai_service.ai_explain(report,requested,excerpt)
    return report


@router.get("/scanner",name="scanner_page",response_class=HTMLResponse,include_in_schema=False)
def scanner_page(request: Request,auth=Depends(get_auth)):
    from app.config import settings
    return render(request,"scanner.html",page="scanner",auth=auth,ai_configured=bool(settings.openai_api_key.strip() and settings.ai_model.strip()))


@router.get("/website-checker",name="website_checker",response_class=HTMLResponse,include_in_schema=False)
def website_checker(request: Request,auth=Depends(get_auth)):
    return render(request,"website_checker.html",page="scanner",auth=auth)


@router.post("/api/scan/message",tags=["Scam detector"],openapi_extra=api_docs(ScanInput))
def message(data: ScanInput=Depends(text_input)):
    combined=(data.value+"\n"+data.context).strip()
    return with_ai(risk_engine.scan_message(combined),data.use_ai,combined)


@router.post("/api/scan/phone",tags=["Scam detector"],openapi_extra=api_docs(ScanInput))
def phone(data: ScanInput=Depends(text_input)):
    return with_ai(risk_engine.scan_phone(data.value,data.context),data.use_ai,data.context)


@router.post("/api/scan/email",tags=["Scam detector"],openapi_extra=api_docs(ScanInput))
def email(data: ScanInput=Depends(text_input)):
    return with_ai(risk_engine.scan_email(data.value,data.context,network_checks.lookup_mx),data.use_ai,data.context)


@router.post("/api/scan/url",tags=["Scam detector"],openapi_extra=api_docs(ScanInput))
def url(data: ScanInput=Depends(text_input)):
    return with_ai(risk_engine.scan_url(data.value,data.context),data.use_ai,data.context)


@router.post("/api/scan/image",tags=["Scam detector"],openapi_extra=api_docs(ImageInput))
def image(data: ImageInput=Depends(image_input)):
    try:
        text,confidence=ocr_service.ocr_image(data.image_base64,data.language)
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from None
    except RuntimeError as exc:
        raise HTTPException(503,str(exc)) from None
    if not text.strip():
        report=risk_engine.result("image",[],["No readable text was extracted. Retake the screenshot or paste the message manually."],extra={"ocr_text":"","ocr_confidence":0})
        report.update(score=None, verdict="INSUFFICIENT EVIDENCE", coverage="None")
        return with_ai(report,False)
    combined=text+"\n"+data.context
    report=risk_engine.scan_message(combined,kind="image",extra={"ocr_text":text,"ocr_confidence":confidence})
    report["observations"].append("OCR can misread characters. Check the extracted text before relying on the result.")
    return with_ai(report,data.use_ai,combined)


@router.post("/api/website/check",tags=["Website security"],openapi_extra=api_docs(ScanInput))
def website(data: ScanInput=Depends(text_input)):
    return with_ai(network_checks.inspect_website(data.value),False)
