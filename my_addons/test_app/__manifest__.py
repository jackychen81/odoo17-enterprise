{
    'name':'My Test App',
    'version':'1.0',
    'summary':'我的测试模块',
    'description':"测试模块的详细描述",
    'category':'',
    'depends': ['base','product','account'],
    'data':[
        'security/ir.model.access.csv',
        'views/l_sale_order_views.xml',
        'views/menu_views.xml',
        'wizard/l_sale_order_wizard.xml',
    ],
    'author':'Jacky',
    'installable':True,
    'application':True,
    'license':'LGPL-3',
}