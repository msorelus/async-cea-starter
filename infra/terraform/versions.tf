terraform {
  required_version = ">= 1.6.0"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "4.78.0"
    }
    azapi = {
      source  = "Azure/azapi"
      version = "2.10.0"
    }
  }

  # backend "azurerm" {
  #   resource_group_name  = "<state-resource-group>"
  #   storage_account_name = "<state-storage-account>"
  #   container_name       = "tfstate"
  #   key                  = "async-cea-starter.tfstate"
  # }
}

provider "azurerm" {
  features {}
  subscription_id = var.subscription_id
}

provider "azapi" {
  subscription_id = var.subscription_id
}
