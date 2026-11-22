variable "prefix" {
  type    = string
  default = "kedroe2e"
}

variable "location" {
  type    = string
  default = "westeurope"
}

variable "alert_email" {
  type = string
}

variable "budget_amount" {
  type    = number
  default = 25
}

variable "cluster_vm_size" {
  type    = string
  default = "Standard_DS3_v2"
}
