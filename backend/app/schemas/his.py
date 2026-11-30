from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)


class PatientCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=64)
    gender: Literal["男", "女", "未知"]
    birth_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    id_card: str = Field(..., min_length=8, max_length=32)
    phone: str = Field(default="", max_length=20)


class RegistrationCreate(BaseModel):
    patient_id: int = Field(..., gt=0)
    doctor_id: int = Field(..., gt=0)
    schedule_id: int = Field(..., gt=0)


class PrescriptionItemCreate(BaseModel):
    drug_id: int = Field(..., gt=0)
    quantity: int = Field(..., gt=0, le=999)
    dosage_note: str = Field(default="口服，每日3次，每次1粒", max_length=120)


class PrescriptionCreate(BaseModel):
    reg_order_id: int = Field(..., gt=0)
    pharmacy_id: int = Field(default=1, gt=0)
    diagnosis_name: str = Field(..., min_length=1, max_length=120)
    icd10_code: str = Field(default="", max_length=20)
    items: List[PrescriptionItemCreate] = Field(..., min_items=1)


class ChargeRequest(BaseModel):
    prescription_id: int = Field(..., gt=0)
    payment_method: Literal["医保统筹", "微信", "支付宝", "现金", "银行卡"] = "医保统筹"


class DispenseRequest(BaseModel):
    receiver_name: str = Field(default="", max_length=64)
    batch_id: Optional[int] = Field(default=None, gt=0)


class InpatientOrderCreate(BaseModel):
    admission_id: int = Field(..., gt=0)
    pharmacy_id: int = Field(default=1, gt=0)
    drug_id: int = Field(..., gt=0)
    quantity: int = Field(..., gt=0, le=999)
    dosage_note: str = Field(default="每日1次，遵医嘱", max_length=120)


class DrugCreate(BaseModel):
    generic_name: str = Field(..., min_length=1, max_length=100)
    trade_name: str = Field(default="", max_length=100)
    alias_name: str = Field(default="", max_length=100)
    specification: str = Field(..., min_length=1, max_length=100)
    dosage_form: str = Field(..., min_length=1, max_length=50)
    insurance_type: Literal["甲类", "乙类", "自费"] = "甲类"
    insurance_code: str = Field(default="", max_length=40)
    manufacturer: str = Field(default="", max_length=100)
    drug_source: str = Field(default="集中采购", max_length=50)
    drug_attribute: str = Field(default="处方药", max_length=50)
    drug_category: str = Field(default="西药", max_length=50)
    pack_size: int = Field(default=1, ge=1)
    unit_price: float = Field(..., gt=0)
    min_stock_alert: int = Field(default=20, ge=0)
    is_controlled: bool = False


class DrugPriceUpdate(BaseModel):
    unit_price: float = Field(..., gt=0)
    reason: str = Field(default="物价调整", max_length=200)


class DrugSettingsUpdate(BaseModel):
    pack_size: Optional[int] = Field(default=None, ge=1)
    min_stock_alert: Optional[int] = Field(default=None, ge=0)
    is_controlled: Optional[bool] = None
    alias_name: Optional[str] = Field(default=None, max_length=100)


class StockAdjustRequest(BaseModel):
    pharmacy_id: int = Field(..., gt=0)
    drug_id: int = Field(..., gt=0)
    batch_id: int = Field(..., gt=0)
    action_type: Literal["调拨", "盘点", "报损", "调换", "退药"]
    quantity: int = Field(..., description="调拨/报损/调换/退药为正整数，盘点为盘点后实际库存数量")
    target_pharmacy_id: Optional[int] = Field(default=None, gt=0)
    remark: str = Field(default="", max_length=200)


class SettlementCreate(BaseModel):
    pharmacy_id: int = Field(..., gt=0)
    period_type: Literal["日结", "月结", "年结"]
    period_label: str = Field(..., min_length=4, max_length=32)


class AIReviewRequest(BaseModel):
    diagnosis_name: str = Field(..., min_length=1, max_length=120)
    icd10_code: str = Field(default="", max_length=20)
    drug_names: List[str] = Field(..., min_items=1)
    patient_age: Optional[int] = Field(default=None, ge=0, le=150)


class AIReviewResponse(BaseModel):
    risk_level: Literal["低风险", "中风险", "高风险"]
    warnings: List[str]
    suggestions: List[str]
    source: Literal["llm", "fallback_rules"]
    disclaimer: str
