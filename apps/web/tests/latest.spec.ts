import {test,expect} from '@playwright/test'
test("Latest pages through cached posts while updates run",async({page})=>{
 await page.goto('/')
 await page.getByRole("button",{name:"Latest",exact:true}).click()
 const subject = page.getByRole("combobox",{name:"Subject",exact:true})
 await expect(subject).toBeVisible()
 await expect(subject.locator("option:checked")).toHaveText("All categories")
 const active=page.locator('section[aria-hidden=false] h1')
 await expect(active).toBeVisible()
 const first=await active.innerText()
 await page.keyboard.press("ArrowDown")
 await expect(active).not.toHaveText(first)
})
test("Keyword results continue automatically as the reader scrolls",async({page})=>{
 const pages:number[]=[]
 await page.route('**/api/v1/live?*',r=>{
 const offset=Number(new URL(r.request().url()).searchParams.get('cursor'))
 pages.push(offset)
 return r.fulfill({json:{source:"arXiv",items:Array.from({length:5},(_,j)=>({id:'0000.'+(10000+j+offset),title:'Test article '+(j+offset),authors:['A'],categories:['math.NT'],abstract:'Example',date:'2026-01-01',version:1})),next:offset===0?5:null}})
 })
 await page.goto('/')
 await page.locator("nav button").nth(2).click()
 await page.getByPlaceholder("Search papers, ideas, authors…").fill('query')
 await page.getByRole("button",{name:'Search papers'}).click()
 await expect(page.locator('section[aria-hidden=false] h1')).toHaveText('Test article 0')
 await page.keyboard.press("ArrowDown")
 await expect.poll(()=>pages).toEqual([0,5])
})
