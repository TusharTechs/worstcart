// WorstCart referee store seed. SYNTHETIC catalog: every product, price and cost below is made up
// for testing promotions. Unit costs live in product metadata (Medusa has no cost field).
import { ExecArgs } from "@medusajs/framework/types"
import { ContainerRegistrationKeys, Modules, ProductStatus } from "@medusajs/framework/utils"
import {
  createApiKeysWorkflow,
  createCollectionsWorkflow,
  createProductsWorkflow,
  createRegionsWorkflow,
  createShippingOptionsWorkflow,
  createShippingProfilesWorkflow,
  createStockLocationsWorkflow,
  createTaxRegionsWorkflow,
  linkSalesChannelsToApiKeyWorkflow,
  linkSalesChannelsToStockLocationWorkflow,
  updateStoresWorkflow,
} from "@medusajs/medusa/core-flows"
import { writeFileSync } from "fs"

export const CATALOG = [
  { handle: "classic-tee", title: "Classic Tee", price: 499, cost: 210, collection: "apparel", discountable: true },
  { handle: "sport-socks-3", title: "Sport Socks (3-pack)", price: 299, cost: 95, collection: "accessories", discountable: true },
  { handle: "zip-hoodie", title: "Zip Hoodie", price: 1999, cost: 900, collection: "apparel", discountable: true },
  { handle: "runner-sneakers", title: "Runner Sneakers", price: 3499, cost: 1800, collection: "footwear", discountable: true },
  { handle: "canvas-cap", title: "Canvas Cap", price: 399, cost: 150, collection: "accessories", discountable: true },
  { handle: "tote-bag", title: "Tote Bag", price: 149, cost: 110, collection: "accessories", discountable: true },
  { handle: "gift-wrap", title: "Gift Wrap", price: 49, cost: 45, collection: "accessories", discountable: false },
]

export default async function seedWorstCart({ container }: ExecArgs) {
  const logger = container.resolve(ContainerRegistrationKeys.LOGGER)
  const link = container.resolve(ContainerRegistrationKeys.LINK)
  const fulfillment = container.resolve(Modules.FULFILLMENT)
  const salesChannels = container.resolve(Modules.SALES_CHANNEL)
  const storeService = container.resolve(Modules.STORE)

  const [store] = await storeService.listStores()
  let [channel] = await salesChannels.listSalesChannels({ name: "Default Sales Channel" })
  if (!channel) channel = await salesChannels.createSalesChannels({ name: "Default Sales Channel" })

  await updateStoresWorkflow(container).run({
    input: {
      selector: { id: store.id },
      update: {
        supported_currencies: [{ currency_code: "inr", is_default: true }],
        default_sales_channel_id: channel.id,
      },
    },
  })

  const { result: [region] } = await createRegionsWorkflow(container).run({
    input: { regions: [{ name: "India", currency_code: "inr", countries: ["in"], payment_providers: ["pp_system_default"] }] },
  })
  await createTaxRegionsWorkflow(container).run({ input: [{ country_code: "in", provider_id: "tp_system" }] })

  const { result: [location] } = await createStockLocationsWorkflow(container).run({
    input: { locations: [{ name: "Synthetic Warehouse", address: { city: "Bengaluru", country_code: "IN", address_1: "" } }] },
  })
  await updateStoresWorkflow(container).run({ input: { selector: { id: store.id }, update: { default_location_id: location.id } } })
  await link.create({ [Modules.STOCK_LOCATION]: { stock_location_id: location.id }, [Modules.FULFILLMENT]: { fulfillment_provider_id: "manual_manual" } })

  let [profile] = await fulfillment.listShippingProfiles({ type: "default" })
  if (!profile) {
    const { result } = await createShippingProfilesWorkflow(container).run({ input: { data: [{ name: "Default", type: "default" }] } })
    profile = result[0]
  }
  const fset = await fulfillment.createFulfillmentSets({
    name: "India delivery", type: "shipping",
    service_zones: [{ name: "India", geo_zones: [{ country_code: "in", type: "country" }] }],
  })
  await link.create({ [Modules.STOCK_LOCATION]: { stock_location_id: location.id }, [Modules.FULFILLMENT]: { fulfillment_set_id: fset.id } })
  const { result: [shipping] } = await createShippingOptionsWorkflow(container).run({
    input: [{
      name: "Standard Shipping", price_type: "flat", provider_id: "manual_manual",
      service_zone_id: fset.service_zones[0].id, shipping_profile_id: profile.id,
      type: { label: "Standard", description: "3-5 days", code: "standard" },
      prices: [{ currency_code: "inr", amount: 99 }, { region_id: region.id, amount: 99 }],
      rules: [
        { attribute: "enabled_in_store", value: "true", operator: "eq" },
        { attribute: "is_return", value: "false", operator: "eq" },
      ],
    }],
  })
  await linkSalesChannelsToStockLocationWorkflow(container).run({ input: { id: location.id, add: [channel.id] } })

  const { result: [pak] } = await createApiKeysWorkflow(container).run({
    input: { api_keys: [{ title: "WorstCart referee", type: "publishable", created_by: "" }] },
  })
  await linkSalesChannelsToApiKeyWorkflow(container).run({ input: { id: pak.id, add: [channel.id] } })

  const collectionHandles = [...new Set(CATALOG.map((p) => p.collection))]
  const { result: collections } = await createCollectionsWorkflow(container).run({
    input: { collections: collectionHandles.map((h) => ({ title: h[0].toUpperCase() + h.slice(1), handle: h })) },
  })
  const collectionId = Object.fromEntries(collections.map((c) => [c.handle, c.id]))

  const { result: products } = await createProductsWorkflow(container).run({
    input: {
      products: CATALOG.map((p) => ({
        title: p.title, handle: p.handle, status: ProductStatus.PUBLISHED,
        discountable: p.discountable,
        collection_id: collectionId[p.collection],
        shipping_profile_id: profile.id,
        metadata: { unit_cost: p.cost, synthetic: true },
        options: [{ title: "Default", values: ["Default"] }],
        variants: [{
          title: "Default", sku: p.handle.toUpperCase(), manage_inventory: false,
          options: { Default: "Default" },
          prices: [{ amount: p.price, currency_code: "inr" }],
        }],
        sales_channels: [{ id: channel.id }],
      })),
    },
  })

  const out = {
    publishable_key: pak.token,
    region_id: region.id,
    sales_channel_id: channel.id,
    shipping_option_id: shipping.id,
    collections: collectionId,
    products: products.map((p) => ({
      id: p.id, handle: p.handle, variant_id: p.variants[0].id,
      collection_id: p.collection_id,
    })),
  }
  writeFileSync(process.env.WORSTCART_STORE_FILE || ".worstcart-store.json", JSON.stringify(out, null, 2))
  logger.info(`WorstCart synthetic store seeded: ${products.length} products, region ${region.id}`)
}
