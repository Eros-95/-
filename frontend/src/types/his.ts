export type UserRole = 'admin' | 'doctor' | 'cashier' | 'pharmacist';

export interface UserInfo {
  id: number;
  username: string;
  full_name: string;
  role: UserRole;
  pharmacy_id?: number | null;
}

export interface Pharmacy {
  id: number;
  code: string;
  name: string;
  location: string;
  require_two_level_audit: number;
}

export interface DrugBatch {
  id: number;
  pharmacy_id: number;
  batch_no: string;
  expiry_date: string;
  quantity: number;
  cost_price: number;
  expiry_status: '正常' | '近效期' | '已过期';
}

export interface Drug {
  id: number;
  generic_name: string;
  trade_name: string;
  alias_name: string;
  specification: string;
  dosage_form: string;
  insurance_type: '甲类' | '乙类' | '自费';
  insurance_code: string;
  manufacturer: string;
  batch_no?: string;
  expiry_date?: string;
  drug_source: string;
  drug_attribute: string;
  drug_category: string;
  pack_size: number;
  unit_price: number;
  min_stock_alert: number;
  is_controlled: number;
  total_stock: number;
  low_stock_alert: boolean;
  has_near_expiry: boolean;
  has_expired: boolean;
  batches: DrugBatch[];
}

export interface Patient {
  id: number;
  name: string;
  gender: string;
  birth_date: string;
  id_card_masked: string;
  phone: string;
}

export interface Schedule {
  id: number;
  doctor_id: number;
  doctor_name: string;
  title: string;
  department_id: number;
  department_name: string;
  schedule_date: string;
  period: string;
  total_slots: number;
  remaining_slots: number;
}

export interface Registration {
  id: number;
  reg_no: string;
  patient_id: number;
  patient_name: string;
  id_card_masked: string;
  doctor_id: number;
  doctor_name: string;
  department_name: string;
  schedule_date: string;
  period: string;
  status: string;
  queue_no: number;
  created_at: string;
}

export interface PrescriptionItem {
  id: number;
  drug_id: number;
  quantity: number;
  unit_price: number;
  subtotal: number;
  dosage_note: string;
  generic_name: string;
  trade_name: string;
  specification: string;
  dosage_form: string;
  insurance_type: string;
  insurance_code: string;
  manufacturer: string;
  batch_no?: string;
  expiry_date?: string;
  drug_category: string;
  is_controlled: number;
}

export interface Prescription {
  id: number;
  rx_no: string;
  reg_order_id: number;
  reg_no: string;
  queue_no: number;
  patient_id: number;
  patient_name: string;
  id_card_masked: string;
  doctor_id: number;
  doctor_name: string;
  department_name: string;
  pharmacy_id: number;
  pharmacy_name: string;
  diagnosis_name: string;
  icd10_code: string;
  status: string;
  total_amount: number;
  receiver_name: string;
  created_at: string;
  paid_at?: string;
  dispensed_at?: string;
  items: PrescriptionItem[];
}

export interface AIReviewResponse {
  risk_level: '低风险' | '中风险' | '高风险';
  warnings: string[];
  suggestions: string[];
  source: 'llm' | 'fallback_rules';
  disclaimer: string;
}
